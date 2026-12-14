# Entrega técnica

**Documento:** SIGA-16 · **Público:** responsáveis institucionais e TI.

| Item | Referência |
| --- | --- |
| Aplicação | SIGA 0.1.0 |
| Componentes | Vue, Nginx, FastAPI e PostgreSQL 16.16 |
| Persistência | PostgreSQL com migrations até 0018 e backup lógico |
| Implantação | Compose, pacote offline com checksum e bootstrap interativo |
| Documentação | MkDocs Material estático, exportações PDF e DOCX |
| Responsáveis | TI pelo ambiente e recuperação. Patrimônio pelos processos e critérios funcionais. Revisores nominais a designar |

## Checklist de homologação

- [ ] Registrar versão, hash das imagens e revisão aplicada.
- [ ] Homologar o host real, VM quando houver, retorno após reboot, DNS, HTTPS e restrições de rede.
- [ ] Criar a conta inicial somente após o aceite da instalação e verificar login e controles por perfil.
- [ ] Validar importação, exportação, auditoria, estoque, histórico e localização.
- [ ] Testar backup, restauração e rollback com evidências. Aprovar RPO, RTO e retenção.
- [ ] Verificar autenticação do portal, páginas técnicas, pesquisa e URLs diretas de download.
- [ ] Transferir acesso ao repositório, automação, inventário, documentação e gestão de segredos por canais autorizados.
- [ ] Identificar quem recebe incidentes e quem aprova mudanças.

A divergência de ambiente é prioritária. O guia disponível cobre Docker no Linux e pacote para Windows 11. Windows Server 2019 com Hyper-V e Ubuntu ainda precisa ser exercitado no destino. Também estão pendentes os limites de carga, a política do portal, as regras de firewall e a revisão das configurações do repositório remoto.
