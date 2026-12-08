"""Excecoes do pipeline."""

class SchemaInvalido(Exception):
    """erro de schema invaldio"""
    pass


class FalhaDownload(Exception):
    """tipo: bloqueado (403), nao_encontrado (404), limite (429), servidor (5xx),
    rede (timeout/conexao), conteudo (veio HTML em vez de CSV), robots (robots.txt proibe)."""

    def __init__(self, tipo, url, status=None, detalhe=""):
        self.tipo, self.url, self.status, self.detalhe = tipo, url, status, detalhe
        msg = tipo + (f" (HTTP {status})" if status else "") + (f": {detalhe}" if detalhe else "")
        super().__init__(f"{msg} - {url[:90]}")
