#!/bin/sh
# Crea los roles de RestoOS y las bases restoos y restoos_test.
# Se ejecuta UNA sola vez, al inicializar el volumen de datos.
# Ver docs/MODELO_MULTI_TENANT.md §4. Ningún rol de aplicación es SUPERUSER ni tiene BYPASSRLS.
set -e

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
  -v owner_pw="$RESTOOS_OWNER_PASSWORD" -v app_pw="$RESTOOS_APP_PASSWORD" -v platform_pw="$RESTOOS_PLATFORM_PASSWORD" <<'EOSQL'
-- Propietario de los objetos (DDL y migraciones). La aplicación nunca lo usa en ejecución.
CREATE ROLE restoos_owner LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEROLE PASSWORD :'owner_pw';
-- Peticiones de tenant: sujeto a RLS.
CREATE ROLE restoos_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE PASSWORD :'app_pw';
-- API de plataforma: solo tablas de plataforma.
CREATE ROLE restoos_platform LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE PASSWORD :'platform_pw';
-- Propietarios sin inicio de sesión de funciones SECURITY DEFINER (se usan desde la fase 1).
CREATE ROLE restoos_provisioner NOLOGIN NOSUPERUSER NOBYPASSRLS;
CREATE ROLE restoos_auth NOLOGIN NOSUPERUSER NOBYPASSRLS;
CREATE ROLE restoos_maintenance NOLOGIN NOSUPERUSER NOBYPASSRLS;
-- Dueño de la aceptación de invitaciones: lo único que puede tocar es la membresía invitada.
CREATE ROLE restoos_invitations NOLOGIN NOSUPERUSER NOBYPASSRLS;
-- Dueño de los puentes del restaurante hacia facturación (reportar pagos, pedir extensiones).
CREATE ROLE restoos_billing NOLOGIN NOSUPERUSER NOBYPASSRLS;
-- El propietario de las migraciones asigna el dueño de las funciones SECURITY DEFINER (ALTER ... OWNER TO).
GRANT restoos_auth, restoos_provisioner, restoos_maintenance, restoos_invitations, restoos_billing TO restoos_owner;
-- restoos_breakglass (BYPASSRLS) NO se crea en desarrollo: es un rol de emergencia fuera de la aplicación (O-23).
CREATE DATABASE restoos OWNER restoos_owner;
CREATE DATABASE restoos_test OWNER restoos_owner;
EOSQL

for db in restoos restoos_test; do
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$db" <<EOSQL
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS citext;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO restoos_app, restoos_platform, restoos_provisioner, restoos_auth, restoos_maintenance, restoos_invitations, restoos_billing;
GRANT ALL ON SCHEMA public TO restoos_owner;
REVOKE CONNECT ON DATABASE $db FROM PUBLIC;
GRANT CONNECT ON DATABASE $db TO restoos_owner, restoos_app, restoos_platform;
EOSQL
done
