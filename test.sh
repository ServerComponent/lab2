#!/usr/bin/env sh
DATABASE_URL="postgresql+psycopg://$POSTGRES_USER:$POSTGRES_PASSWORD@localhost:5432/test_db" pytest -v "$@"