-- ============================================================================
-- polleria_borrar_tablas.sql — BORRA todas las tablas, la vista y el procedimiento
-- de polleria_db (estructura + datos). Útil para empezar desde cero en Aiven.
--
-- ⚠ IRREVERSIBLE: haz antes un respaldo si hay datos que quieras conservar:
--     mysqldump -h HOST -P PUERTO -u avnadmin -p --ssl-mode=REQUIRED --set-gtid-purged=OFF polleria_db > respaldo.sql
--
-- Uso:
--     mysql -h HOST -P PUERTO -u avnadmin -p --ssl-mode=REQUIRED < polleria_borrar_tablas.sql
-- Después se vuelve a crear todo con:
--     mysql -h HOST -P PUERTO -u avnadmin -p --ssl-mode=REQUIRED --default-character-set=utf8mb4 < polleria_db.sql
--
-- No borra la base de datos en sí (Aiven la conserva). Para borrarla también, descomenta
-- la última línea.
-- ============================================================================

USE `polleria_db`;
SET FOREIGN_KEY_CHECKS = 0;

DROP VIEW IF EXISTS `vw_dataset_demanda_diaria`;
DROP PROCEDURE IF EXISTS `completar_historial_simulado`;

DROP TABLE IF EXISTS `predicciones`;
DROP TABLE IF EXISTS `audit_log`;
DROP TABLE IF EXISTS `notificaciones`;
DROP TABLE IF EXISTS `crm_interacciones`;
DROP TABLE IF EXISTS `promociones`;
DROP TABLE IF EXISTS `inventario_movimientos`;
DROP TABLE IF EXISTS `detalle_compras`;
DROP TABLE IF EXISTS `compras`;
DROP TABLE IF EXISTS `pedidos`;
DROP TABLE IF EXISTS `detalle_ventas`;
DROP TABLE IF EXISTS `ventas`;
DROP TABLE IF EXISTS `caja_egresos`;
DROP TABLE IF EXISTS `caja`;
DROP TABLE IF EXISTS `clientes`;
DROP TABLE IF EXISTS `proveedores`;
DROP TABLE IF EXISTS `productos`;
DROP TABLE IF EXISTS `categorias`;
DROP TABLE IF EXISTS `configuracion`;
DROP TABLE IF EXISTS `usuarios`;
DROP TABLE IF EXISTS `roles`;

SET FOREIGN_KEY_CHECKS = 1;

-- Comprobación: debe devolver 0 filas
SELECT table_name, table_type FROM information_schema.tables WHERE table_schema = 'polleria_db';

-- DROP DATABASE IF EXISTS `polleria_db`;
