"""Create fresh, private configuration on a NEW host; never replace credentials."""
import argparse
import os
from pathlib import Path
import re
import secrets


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--domain", required=True)
    parser.add_argument("--support-email", default="", help="Contato de suporte opcional.")
    parser.add_argument("--directory", type=Path, default=Path(__file__).resolve().parent.parent)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+", args.domain):
        parser.error("Informe apenas um domínio válido, sem https:// nem caminho.")
    args.support_email = args.support_email.strip()
    if args.support_email and not re.fullmatch(r"[A-Za-z0-9.!#%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", args.support_email):
        parser.error("Informe um e-mail de suporte válido.")
    root = args.directory.resolve()
    root.mkdir(parents=True, exist_ok=True)
    config = root / ".env.aws"
    private = root / ".deploy-secrets"
    if config.exists() or private.exists():
        parser.error("Configuração já existente. Nada foi sobrescrito; preserve as credenciais.")
    os.umask(0o077)
    private.mkdir(mode=0o700)
    password = secrets.token_hex(32)
    values = {
        "postgres_password": password,
        "django_secret_key": secrets.token_urlsafe(64),
        "database_url": f"postgresql://bkcapta:{password}@db:5432/bkcapta",
    }
    for name, value in values.items():
        path = private / name
        path.write_text(value + "\n")
        # Parent is 0700; file binds are readable by the non-root application.
        path.chmod(0o444)
    config.write_text(
        f"BKCAPTA_DOMAIN={args.domain}\nALLOWED_HOSTS={args.domain}\n"
        f"CSRF_TRUSTED_ORIGINS=https://{args.domain}\n"
        f"BKCAPTA_SUPPORT_EMAIL={args.support_email}\n"
    )
    config.chmod(0o600)
    print("Configuração criada; segredos privados não foram exibidos. Nenhum serviço iniciado.")


if __name__ == "__main__":
    main()
