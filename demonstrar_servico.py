"""Demonstracao do servico. Com a API no ar:  python demonstrar_servico.py"""
import argparse
import sys

import requests


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000")
    url = ap.parse_args().url
    try:
        saude = requests.get(f"{url}/health", timeout=10).json()
        resposta = requests.get(f"{url}/demonstracao", timeout=30)
    except requests.ConnectionError:
        sys.exit(f"API fora do ar em {url}. Rode: uvicorn api:app --port 8000")
    print("Saúde:", saude)
    if not resposta.ok:
        sys.exit(f"Erro {resposta.status_code}: {resposta.json().get('detail')}")
    r = resposta.json()
    print(f"\nMês: {r['mes']}  |  Modelo: {r['modelo']} (treinado até {r['treinado_ate']})")
    print(f"Previsão: {r['bandeira_prevista']}  |  Cobrança adicional: {r['cobranca_prevista']}")
    for classe, p in sorted(r["probabilidades"].items(), key=lambda x: -x[1]):
        print(f"  {classe:<12} {p:7.2%}")
    print(f"Oficial ANEEL: {r['bandeira_oficial_aneel']}  |  Acertou: {r['acertou']}")


if __name__ == "__main__":
    main()
