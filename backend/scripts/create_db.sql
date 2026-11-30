-- Rooh & Clay: run once as the postgres superuser (e.g. in DBeaver)
CREATE ROLE rooh_app WITH LOGIN PASSWORD 'CHANGE_ME' NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE DATABASE rooh_and_clay OWNER rooh_app ENCODING 'UTF8';
CREATE DATABASE rooh_and_clay_test OWNER rooh_app ENCODING 'UTF8';
