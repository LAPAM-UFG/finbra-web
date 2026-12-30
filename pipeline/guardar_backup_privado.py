"""Preserva os backups de recuperação dos workflows fora das camadas públicas."""
import argparse
import hashlib
import os
import re
from pathlib import Path


def componente(valor):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", valor):
        raise ValueError("Identificador inválido para backup")
    return valor


def guardar(s3, bucket, raiz, run, attempt, job, rotina="base"):
    prefixo = "backups/actions/" + "/".join(map(componente, (run, attempt, job, rotina)))
    raiz = Path(raiz)
    if not raiz.exists():
        return 0
    if raiz.is_symlink() or not raiz.is_dir():
        raise ValueError("Pasta de backup inválida")
    quantidade = 0
    for caminho in sorted(raiz.rglob("*")):
        if caminho.is_symlink():
            raise ValueError("Link simbólico no backup")
        if not caminho.is_file():
            continue
        relativo = caminho.relative_to(raiz).as_posix()
        chave = f"{prefixo}/{relativo}"
        with caminho.open("rb") as arquivo:
            digest = hashlib.file_digest(arquivo, "sha256").hexdigest()
        s3.upload_file(str(caminho), bucket, chave, ExtraArgs={
            "Metadata": {"sha256": digest}, "CacheControl": "private, no-store",
        })
        meta = s3.head_object(Bucket=bucket, Key=chave)
        if meta["ContentLength"] != caminho.stat().st_size or meta.get("Metadata", {}).get("sha256") != digest:
            raise IOError("Não foi possível verificar o backup privado")
        quantidade += 1
    return quantidade


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raiz", required=True, type=Path)
    parser.add_argument("--rotina", default="base")
    args = parser.parse_args()
    if not args.raiz.exists():
        print("Sem backup para guardar.")
        return
    from r2 import cliente
    s3, bucket = cliente()
    qtd = guardar(s3, bucket, args.raiz, os.environ["GITHUB_RUN_ID"],
                  os.environ["GITHUB_RUN_ATTEMPT"], os.environ["GITHUB_JOB"], args.rotina)
    print(f"Backup privado conferido: {qtd} arquivos.")


if __name__ == "__main__":
    main()
