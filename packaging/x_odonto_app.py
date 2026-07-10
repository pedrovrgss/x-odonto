"""Ponto de entrada para o empacotamento com PyInstaller.

Mantido separado do pacote para que o PyInstaller analise a partir de um
script concreto. Executa a mesma funcao usada pelo comando `x-odonto`.
"""
from x_odonto.app.main import main

if __name__ == "__main__":
    raise SystemExit(main())
