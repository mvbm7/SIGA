"""Reavalia suspeitas da base em lotes, sem alterar fichas patrimoniais."""
import argparse
from time import sleep

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import engine
from .duplicates import reconcile
from .models import Asset


def scan(batch_size):
    cursor = total = 0
    with Session(engine) as db:
        upper = db.scalar(select(func.max(Asset.id))) or 0
    while cursor < upper:
        with Session(engine) as db:
            rows = db.scalars(select(Asset).where(Asset.id > cursor, Asset.id <= upper)
                              .order_by(Asset.id).limit(batch_size)).all()
            if not rows:
                break
            for row in rows:
                reconcile(db, row)
            cursor = rows[-1].id
            total += len(rows)
            db.commit()
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lote", type=int, default=100)
    parser.add_argument("--intervalo-minutos", type=int, default=0,
                        help="Intervalo entre varreduras. Zero executa uma única vez.")
    args = parser.parse_args()
    if not 1 <= args.lote <= 500 or args.intervalo_minutos < 0:
        parser.error("Informe um tamanho de lote entre 1 e 500 e um intervalo não negativo.")
    while True:
        with engine.connect() as lock:
            if lock.scalar(select(func.pg_try_advisory_lock(9207134))):
                try:
                    print(f"Fichas verificadas: {scan(args.lote)}.", flush=True)
                finally:
                    lock.execute(select(func.pg_advisory_unlock(9207134)))
            else:
                print("Já existe uma varredura em execução.", flush=True)
        if not args.intervalo_minutos:
            break
        sleep(args.intervalo_minutos * 60)


if __name__ == "__main__":
    main()
