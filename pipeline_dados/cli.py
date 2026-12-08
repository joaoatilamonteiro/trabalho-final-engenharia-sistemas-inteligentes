"""Argumentos de linha de comando."""

import argparse
from datetime import date


def ler_argumentos():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ano-ini", type=int, default=2015)
    ap.add_argument("--ano-fim", type=int, default=date.today().year)
    ap.add_argument("--dest", default="dados")
    ap.add_argument("--sem-extras", action="store_true", help="so ANEEL + EAR")
    ap.add_argument("--sem-gsf", action="store_true", help="nao usa o GSF")
    ap.add_argument("--gsf-lag", type=int, default=2, help="defasagem do GSF em meses (padrao 2)")
    ap.add_argument("--pular-download", action="store_true")
    a = ap.parse_args()
    return a
