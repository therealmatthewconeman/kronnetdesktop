#!/bin/sh
# dist.sh - arma kronnet-VERSION.tar.gz, listo para repartir (se instala con ./install.sh)

set -e
cd "$(dirname "$0")"

VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' kronnet/__init__.py)
NAME="kronnet-$VERSION"

tar czf "$NAME.tar.gz" \
    --transform "s,^,$NAME/," \
    --exclude='__pycache__' --exclude='*.tar.gz' \
    bin kronnet data src tools install.sh uninstall.sh dist.sh README.md LICENSE

echo "listo: $NAME.tar.gz"
