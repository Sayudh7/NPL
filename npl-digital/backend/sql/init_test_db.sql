-- Creates a dedicated test database inside the PostgreSQL container
-- so pytest integration tests never pollute development data.
SELECT 'CREATE DATABASE npl_digital_test'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'npl_digital_test')\gexec
