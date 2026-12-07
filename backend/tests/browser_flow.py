"""Executa o fluxo real com ChromeDriver e um banco exclusivo para navegador."""
import os
from contextlib import suppress
from decimal import Decimal
from pathlib import Path
from secrets import token_hex, token_urlsafe
from subprocess import DEVNULL, Popen
from tempfile import TemporaryDirectory
from time import monotonic, sleep

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from siga.config import database_url, demo, engine, origin
from siga.auth import password_hash
from siga.demo import add_demo
from siga.models import Asset, Category, History, LoginSession

ELEMENT = "element-6066-11e4-a52e-4f735466cecf"


def wait_for(callback):
    deadline = monotonic() + 15
    while monotonic() < deadline:
        if result := callback():
            return result
        sleep(0.1)
    raise AssertionError("Tempo esgotado aguardando estado do navegador.")


def run_flow(client, passwords, sector_id, baseline):
    with TemporaryDirectory(prefix="siga-chrome-") as profile:
        capabilities = {
            "browserName": "chrome",
            "pageLoadStrategy": "eager",
            "goog:loggingPrefs": {"browser": "ALL"},
            "goog:chromeOptions": {
                "binary": os.environ["SIGA_CHROME"],
                "args": ["--headless", "--disable-gpu", "--disable-dev-shm-usage",
                         "--disable-background-networking", "--no-first-run",
                         f"--user-data-dir={profile}", "--window-size=1440,1000"],
            },
        }
        if os.getenv("SIGA_CHROME_NO_SANDBOX") == "1":
            capabilities["goog:chromeOptions"]["args"].append("--no-sandbox")
        response = client.post("/session", json={"capabilities": {"alwaysMatch": capabilities}})
        response.raise_for_status()
        prefix = "/session/" + response.json()["value"]["sessionId"]

        def call(method, path, body=None):
            response = client.request(method, prefix + path, json=body)
            if response.status_code == 404:
                return None
            response.raise_for_status()
            return response.json()["value"]

        def find(selector):
            item = wait_for(lambda: call("POST", "/element", {"using": "css selector", "value": selector}))
            return "/element/" + item[ELEMENT]

        def script(source, *args):
            return call("POST", "/execute/sync", {"script": source, "args": list(args)})

        def click(selector):
            call("POST", find(selector) + "/click", {})

        def fill(selector, value):
            path = find(selector)
            call("POST", path + "/clear", {})
            call("POST", path + "/value", {"text": value})

        def body_mentions(value):
            try:
                wait_for(lambda: script("return document.body.innerText.includes(arguments[0])", value))
            except AssertionError as error:
                heading = script("return document.querySelector('h1')?.textContent")
                alert = script("return document.querySelector('[role=alert]')?.textContent")
                print("Console:", call("POST", "/log", {"type": "browser"}))
                print("URL:", call("GET", "/url"), "Estado do formulário:", script("return document.querySelector('form button')?.textContent"))
                raise AssertionError(f"Texto esperado: {value!r}. Tela: {heading!r}. Alerta: {alert!r}.") from error

        def button(label):
            path = wait_for(lambda: call("POST", "/element", {
                "using": "xpath", "value": f"//button[normalize-space(.)='{label}']",
            }))
            call("POST", "/element/" + path[ELEMENT] + "/click", {})

        def accessibility(label):
            source = os.getenv("SIGA_AXE_SCRIPT")
            if not source:
                return
            script(Path(source).read_text())
            result = call("POST", "/execute/async", {"args": [], "script": """
                const done = arguments[0];
                const animations = document.getAnimations().filter(a => Number.isFinite(a.effect?.getComputedTiming().endTime));
                Promise.allSettled(animations.map(a => a.finished))
                  .then(() => axe.run({runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}}))
                  .then(({violations}) => done(violations.map(({id, nodes}) => [id, nodes.map(n => n.target)])))
                  .catch(error => done(String(error)));
            """})
            print(f"Acessibilidade ({label}): {result}")
            assert result == []

        try:
            call("POST", "/url", {"url": origin + "/patrimonios"})
            wait_for(lambda: call("GET", "/url").endswith("/entrar"))
            accessibility("login")
            fill("input[autocomplete=username]", "estagiario.demo@siga.example")
            fill("input[type=password]", passwords[1])
            click("[aria-label='Mostrar senha']")
            assert script("return document.querySelector('#login-password').type === 'text'")
            click("[aria-label='Ocultar senha']")
            assert script("return document.querySelector('#login-password').type === 'password'")
            click("form button.primary")
            body_mentions("Bens cadastrados recentemente")
            click("[aria-label='Ativar tema escuro']")
            assert script("return document.documentElement.dataset.theme") == "dark"
            accessibility("visão geral no tema escuro")
            call("POST", "/refresh", {})
            body_mentions("Bens cadastrados recentemente")
            assert script("return document.documentElement.dataset.theme") == "dark"
            click("[aria-label='Ativar tema claro']")
            click("a[href='/estoque']")
            body_mentions("Estoque patrimonial")
            fill("#stock-deposit-name", "Depósito do estagiário")
            button("Salvar depósito")
            body_mentions("Depósito do estagiário")
            assert script("return !document.querySelector('nav a[href=\"/auditoria\"]')")
            click("a[href='/patrimonios']")
            find(".sector-card")
            script("document.querySelector('.sector-card').scrollIntoView({block: 'center'})")
            wait_for(lambda: script("""const card = document.querySelector('.sector-card');
                const box = card.getBoundingClientRect();
                const hit = document.elementFromPoint(box.left + 8, box.top + 8);
                if (!hit?.matches('.sector-card-link')) return false;
                hit.click();
                return true;"""))
            wait_for(lambda: "/patrimonios/setor/" in call("GET", "/url"))
            click("a[href='/patrimonios']")
            click(f"a[href='/patrimonios/novo?setor={sector_id}']")
            number = "0000" + token_hex(6)
            fill("form input[maxlength='80']", number)
            fill("form input[maxlength='160']", "Patrimônio do teste de navegador")
            assert script("return [...document.querySelectorAll('form select')].some(el => el.value === arguments[0])",
                          str(sector_id))
            fill("[inputmode=decimal]", "12,50")
            click("form button.primary")
            body_mentions("Patrimônio cadastrado.")
            body_mentions(number)
            click("a[href$='/editar']")
            fill("[inputmode=decimal]", "30,75")
            click("form button.primary")
            body_mentions("Alterações salvas.")
            body_mentions("30,75")
            script("window.dispatchEvent(new KeyboardEvent('keydown', {key: 'k', ctrlKey: true}))")
            find("dialog[open] input")
            assert script("return document.activeElement === document.querySelector('dialog input')")
            fill("dialog input", "sem resultado fictício")
            fill("dialog input", number)
            wait_for(lambda: script("""return document.querySelector('[role=option]')?.textContent.includes(arguments[0])""", number))
            script("document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true}))")
            wait_for(lambda: script("return !document.querySelector('dialog[open]')"))
            body_mentions("Ficha patrimonial")
            call("POST", "/url", {"url": origin + "/"})
            body_mentions("Patrimônio do teste de navegador")
            click("main a[href='/relatorios']")
            body_mentions(format(baseline + Decimal("30.75"), ",.2f").translate(str.maketrans(".,", ",.")))
            wait_for(lambda: script("return !!document.querySelector('.metric.scroll-revealed')"))
            assert script("return !document.querySelector('.methodology').classList.contains('scroll-revealed')")
            charts = script("return [...document.querySelectorAll('.chart')].flatMap((el, i) => el.offsetHeight ? [i] : [])")
            assert len(charts) >= 5
            for index in charts:
                script("document.querySelectorAll('.chart')[arguments[0]].scrollIntoView({block: 'center'})", index)
                wait_for(lambda: script("return !!document.querySelectorAll('.chart')[arguments[0]].querySelector('svg')", index))
            script("document.querySelector('.methodology').scrollIntoView({block: 'center'})")
            wait_for(lambda: script("return !!document.querySelector('.methodology.scroll-revealed')"))
            script("window.sigaTestChart = document.querySelector('.activity-panel .chart svg')")
            frames = call("POST", "/execute/async", {"args": [], "script": """
                const done = arguments[0];
                const svg = window.sigaTestChart;
                const shapes = new Set();
                const start = performance.now();
                const button = [...document.querySelectorAll('.activity-tabs button')]
                  .find(button => button.textContent.trim() === 'Planilhas confirmadas');
                button.click();
                function sample(time) {
                  shapes.add(svg.innerHTML);
                  if (time - start < 950) requestAnimationFrame(sample);
                  else done(shapes.size);
                }
                requestAnimationFrame(sample);
            """})
            assert frames > 2, f"Esperados estados intermediários do gráfico, observados: {frames}."
            body_mentions("Atividade da equipe · Planilhas confirmadas")
            assert script("return window.sigaTestChart === document.querySelector('.activity-panel .chart svg')")
            call("POST", "/goog/cdp/execute", {"cmd": "Emulation.setEmulatedMedia", "params": {
                "features": [{"name": "prefers-reduced-motion", "value": "reduce"}],
            }})
            wait_for(lambda: script("return getComputedStyle(document.querySelector('.methodology')).animationName === 'none'"))
            call("POST", "/goog/cdp/execute", {"cmd": "Emulation.setEmulatedMedia", "params": {"features": []}})
            with Session(engine) as db:
                asset = db.scalar(select(Asset).where(Asset.numero_patrimonio == number))
                events = db.scalars(select(History).where(History.bem_id == asset.id).order_by(History.versao)).all()
                assert [event.operacao for event in events] == ["INCLUSAO", "EDICAO"]
                assert events[-1].depois["valor_aquisicao"] == "30.75"
            click("nav a[href='/analise']")
            body_mentions("SIGA Inteligência")
            fill('form[aria-label="Enviar mensagem"] textarea', 'Qual é o total de patrimônios?')
            button("Enviar")
            body_mentions("Consulta realizada com dados do SIGA.")
            body_mentions("Total de patrimônios")
            button("Fixar")
            body_mentions("Desafixar")
            call("POST", "/refresh", {})
            body_mentions("SIGA Inteligência")
            body_mentions("Fixadas")
            click(".topbar a[href='/perfil']")
            body_mentions("Minha atividade recente")
            body_mentions("Cadastro de bem")
            click("a[href='/perfil?aba=minha-conta']")
            fill("input[autocomplete=nickname]", "Estagiário atualizado no teste")
            button("Salvar nome de exibição")
            body_mentions("Nome de exibição atualizado.")
            click("a[href='/perfil?aba=seguranca']")
            body_mentions("Sessões ativas")
            body_mentions("Sessão atual")
            click("a[href='/perfil?aba=desempenho']")
            body_mentions("Bens cadastrados")
            assert script("return document.querySelector('.topbar a[href=\"/perfil\"]').innerText.includes('E')")
            call("POST", "/goog/cdp/execute", {"cmd": "Emulation.setDeviceMetricsOverride", "params": {
                "width": 390, "height": 800, "deviceScaleFactor": 1, "mobile": False,
            }})
            assert script("return document.documentElement.scrollWidth <= innerWidth")
            click("[aria-label='Abrir menu']")
            assert script("""return !!document.querySelector('.mobile-open .sidebar-footer button[aria-label="Sair"]')""")
            script("document.querySelector('[aria-label=Sair]').scrollIntoView({block: 'nearest'})")
            click("[aria-label='Sair']")
            body_mentions("Entrar no SIGA")
            call("POST", "/goog/cdp/execute", {"cmd": "Emulation.clearDeviceMetricsOverride", "params": {}})
            fill("input[autocomplete=username]", "titular.demo@siga.example")
            fill("input[type=password]", passwords[0])
            click("form button.primary")
            body_mentions("Bens cadastrados recentemente")
            click("a[href='/estoque']")
            body_mentions("Depósito do estagiário")
            fill("#stock-deposit-name", "Depósito do titular")
            button("Salvar depósito")
            body_mentions("Depósito do titular")
            click("a[href='/patrimonios']")
            button("Prédios e salas")
            fill("form[aria-label='Cadastrar prédio'] input", "Prédio do navegador")
            click("form[aria-label='Cadastrar prédio'] button")
            body_mentions("Prédio cadastrado.")
            wait_for(lambda: script("return !!document.querySelector('option') && [...document.querySelectorAll('option')].some(el => el.text === 'Prédio do navegador')"))
            script("""const el = document.querySelector("form[aria-label='Cadastrar sala'] select");
                el.selectedIndex = [...el.options].findIndex(option => option.text === 'Prédio do navegador');
                el.dispatchEvent(new Event('change', {bubbles: true}));""")
            fill("form[aria-label='Cadastrar sala'] input", "Sala do navegador")
            click("form[aria-label='Cadastrar sala'] button")
            body_mentions("Sala cadastrada.")
            call("POST", "/goog/cdp/execute", {"cmd": "Emulation.setDeviceMetricsOverride", "params": {
                "width": 360, "height": 800, "deviceScaleFactor": 1, "mobile": False,
            }})
            assert script("return document.documentElement.scrollWidth <= innerWidth")
            accessibility("prédios e salas em tela estreita")
            call("POST", "/goog/cdp/execute", {"cmd": "Emulation.clearDeviceMetricsOverride", "params": {}})
            click("nav a[href='/']")
            click("main a[href='/patrimonios']")
            click(f"a[href='/patrimonios/novo?setor={sector_id}']")
            click('[aria-label="Modo de cadastro"] a[href*="modo=planilha"]')
            body_mentions("Arquivo da planilha")
            script("""const all = document.querySelectorAll('#import-title + p + .form-grid select');
                for (const select of all) {
                    select.selectedIndex = 1;
                    select.dispatchEvent(new Event('change', {bubbles: true}));
                }""")
            imported_number = "PLAN" + token_urlsafe(6)
            script(r"""const transfer = new DataTransfer();
                transfer.items.add(new File(['numero_patrimonio;nome;fabricante\n' + arguments[0] +
                    ';Bem da planilha;   \n'], 'bens.csv', {type: 'text/csv'}));
                const input = document.querySelector('input[type=file]');
                input.files = transfer.files;
                input.dispatchEvent(new Event('change', {bubbles: true}));""", imported_number)
            button("Ler colunas")
            button("Gerar prévia")
            body_mentions("1 bem válido")
            button("Confirmar importação")
            body_mentions("1 bem cadastrado com histórico")
            click("main a[href$='/editar']")
            body_mentions(imported_number)
            assert script("""return [...document.querySelectorAll('form label')].some(label =>
                label.textContent.trim() === 'Fabricante' && label.querySelector('input').value === '')""")
            script("""const field = [...document.querySelectorAll('form label')].find(label =>
                label.textContent.trim() === 'Fabricante').querySelector('input');
                field.value = 'Fabricante fictício';
                field.dispatchEvent(new Event('input', {bubbles: true}));""")
            click("form button.primary")
            body_mentions("Fabricante fictício")
            click("a[href='/auditoria']")
            wait_for(lambda: script("return !!document.querySelector('.page-heading button:not(:disabled)')"))
            button("Abrir sessão")
            fill("input[placeholder='Nome, patrimônio ou série']", number)
            button("Buscar")
            wait_for(lambda: script("""const options = [...document.querySelectorAll('.audit-checkbox')];
                return options.length === 1 && options[0].textContent.includes(arguments[0]);""", number))
            click("input[type=checkbox]")
            fill("input[maxlength='160']:not([placeholder])", "Auditoria de navegador")
            button("Confirmar abertura")
            body_mentions("Auditoria de navegador")
            wait_for(lambda: script("return document.querySelector('.status-heading .status-chip[data-signal=info]')?.textContent === 'Aberta'"))
            click("input[type=checkbox]")
            button("Encerrar sessão")
            body_mentions("Auditoria de navegador")
            wait_for(lambda: script("return document.querySelector('.status-heading .status-chip[data-signal=warning]')?.textContent === 'Incompleto'"))
            accessibility("inspeção de auditoria")
            click(".inbox-trigger")
            body_mentions("Auditoria incompleta")
            button("Marcar todas como lidas")
            body_mentions("0 notificações não lidas")
            button("Pendências")
            body_mentions("Sessão encerrada com itens incompletos")
            button("Fechar")
            button("Aprovar resultado")
            body_mentions("Resultado aprovado em")
            button("Reabrir sessão")
            body_mentions("Auditoria de navegador")
            wait_for(lambda: script("return document.querySelector('.status-heading .status-chip[data-signal=info]')?.textContent === 'Aberta'"))
            created = call("POST", "/execute/async", {"args": [], "script": """
                const done = arguments[0];
                async function seed() {
                  for (const n of [1, 2]) {
                    const response = await fetch('/api/bens', {method: 'POST', headers: {'Content-Type': 'application/json'},
                      body: JSON.stringify({numero_patrimonio: 'DUP-NAVEGADOR-' + n,
                        nome: 'Equipamento do navegador ' + n, numero_serie: 'QAZ-TESTE-7654'})});
                    if (response.status !== 201) return false;
                  }
                  return true;
                }
                seed().then(done, () => done(false));
            """})
            assert created
            call("POST", "/url", {"url": origin + "/"})
            body_mentions("Monitoramento de duplicidades")
            click("a[href='/patrimonios/duplicidades']")
            body_mentions("DUP-NAVEGADOR-1")
            click(".overview-list a[href*='suspeita=']")
            body_mentions("Número de série idêntico")
            assert script("return document.querySelectorAll('table tbody tr').length > 5")
            accessibility("comparação de duplicidades no tema claro")
            click("[aria-label='Ativar tema escuro']")
            accessibility("comparação de duplicidades no tema escuro")
            click("nav a[href='/patrimonios']")
            button("Novo setor")
            fill("form[aria-label='Cadastrar setor'] input", "Setor temporário")
            script("""const select = document.querySelector("form[aria-label='Cadastrar setor'] select");
                select.selectedIndex = [...select.options].findIndex(option => option.text === 'Prédio do navegador');
                select.dispatchEvent(new Event('change', {bubbles: true}));""")
            click("form[aria-label='Cadastrar setor'] button")
            wait_for(lambda: script("""return [...document.querySelectorAll('.sector-building-groups section')].some(group =>
                group.querySelector('h2').textContent === 'Prédio do navegador' && group.textContent.includes('Setor temporário'));"""))
            click("[aria-label='Excluir setor Setor temporário']")
            button("Cancelar")
            assert script("return !document.querySelector('dialog.sector-removal[open]')")
            click("[aria-label='Excluir setor Setor temporário']")
            fill("#remove-sector-password", "senha-incorreta")
            button("Confirmar exclusão")
            body_mentions("A senha informada está incorreta.")
            fill("#remove-sector-password", passwords[0])
            button("Confirmar exclusão")
            body_mentions("Setor excluído.")
            wait_for(lambda: script("""return !document.querySelector('[aria-label="Excluir setor Setor temporário"]')"""))
            if os.getenv("SIGA_CONQUISTAS_MODO") == "demonstracao":
                click("nav a[href='/']")
                click("a[href='/conquistas/administracao']")
                body_mentions("Administração de Conquistas")
                button("Novo desafio")
                body_mentions("Salvar rascunho")
                click("[aria-label='Sair']")
                fill("input[autocomplete=username]", "estagiario.demo@siga.example")
                fill("input[type=password]", passwords[1])
                click("form button.primary")
                click(".topbar a[href='/perfil']")
                body_mentions("Minha atividade recente")
                click(".profile-tabs a[href='/perfil?aba=conquistas']")
                wait_for(lambda: call("GET", "/url").endswith("/perfil?aba=conquistas"))
                body_mentions("Meu desempenho")
                click("#conquistas input[type=checkbox]")
                click("#conquistas label:nth-of-type(2) input")
                button("Salvar preferências")
                body_mentions("Preferências salvas.")
                xp = call("POST", "/execute/async", {"args": [], "script": """
                    const done = arguments[0];
                    async function add() {
                      const refs = await fetch('/api/referencias').then(response => response.json());
                      const response = await fetch('/api/bens', {method: 'POST', headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({numero_patrimonio: 'XP-NAVEGADOR', nome: 'Bem de experiência',
                          descricao: 'Descrição de teste', categoria_id: refs.categoria_id[0].id,
                          predio_id: refs.predio_id[0].id, setor_id: refs.setor_id.find(s => !s.predio_id).id})});
                      return (await response.json()).xp_concedido;
                    }
                    add().then(done, () => done(null));
                """})
                assert xp == 10
                call("POST", "/url", {"url": origin + "/perfil?aba=conquistas"})
                body_mentions("10 XP válidos")
                body_mentions("Primeiro passo")
                click("[aria-label='Ver experiência']")
                body_mentions("XP para o próximo nível")
                accessibility("experiência e perfil")
        finally:
            with suppress(httpx.TimeoutException):
                client.delete(prefix, timeout=3).raise_for_status()


def main():
    if not demo or not database_url.database.endswith("_browser_test"):
        raise SystemExit("Use um banco dedicado com sufixo _browser_test e SIGA_DEMO=true.")
    passwords = [token_urlsafe(24), token_urlsafe(24)]
    with Session(engine) as db:
        users, sector = add_demo(db, passwords)
        if db.scalar(select(Category.id).limit(1)) is None:
            db.add(Category(nome="Categoria do navegador"))
        baseline = db.scalar(select(func.coalesce(func.sum(Asset.valor_aquisicao), 0)))
        for user, password in zip(users, passwords, strict=True):
            user.senha_hash = password_hash(password)
        db.execute(delete(LoginSession))
        db.commit()
        sector_id = sector.id
    driver = Path(os.environ["SIGA_CHROMEDRIVER"])
    process = Popen([str(driver), "--port=9515", "--allowed-ips=127.0.0.1"], stdout=DEVNULL, stderr=DEVNULL)
    with httpx.Client(base_url="http://127.0.0.1:9515", timeout=30, trust_env=False) as client:
        def ready():
            try:
                return client.get("/status").is_success
            except httpx.ConnectError:
                return False
        try:
            wait_for(ready)
            run_flow(client, passwords, sector_id, baseline)
        finally:
            process.terminate()
            process.wait(timeout=10)
    print("Fluxo de navegador verificado: login, temas, ficha, histórico, dashboard, logout, prédios, salas, auditoria e inspeção.")


if __name__ == "__main__":
    main()
