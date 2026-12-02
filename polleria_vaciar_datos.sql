-- ============================================================================
-- polleria_vaciar_datos.sql — DEJA LA BASE SIN DATOS DE OPERACIÓN, conservando la
-- estructura (tablas, vista y procedimiento).
--
-- Vacía: ventas, detalle de ventas, caja, pedidos, compras, inventario, clientes, CRM,
--        promociones, proveedores, notificaciones, auditoría y predicciones.
-- Conserva: roles, usuarios, configuración, categorías y productos (sin ellos no se
--           puede iniciar sesión ni vender). Para vaciarlos también, descomenta el bloque final.
--
-- Uso típico: arrancar la operación REAL de la pollería sin los datos simulados
-- (luego, en Demanda (IA) > Configuración, poner "Rótulo de ventas nuevas" = real).
-- ⚠ Sin historial reciente el modelo usará la regla de respaldo hasta acumular 7 días con ventas.
--
-- ⚠ IRREVERSIBLE: haz antes un respaldo con mysqldump (ver polleria_borrar_tablas.sql).
-- Uso:
--     mysql -h HOST -P PUERTO -u avnadmin -p --ssl-mode=REQUIRED < polleria_vaciar_datos.sql
-- ============================================================================

USE `polleria_db`;
SET FOREIGN_KEY_CHECKS = 0;

TRUNCATE TABLE `predicciones`;
TRUNCATE TABLE `audit_log`;
TRUNCATE TABLE `notificaciones`;
TRUNCATE TABLE `crm_interacciones`;
TRUNCATE TABLE `promociones`;
TRUNCATE TABLE `inventario_movimientos`;
TRUNCATE TABLE `detalle_compras`;
TRUNCATE TABLE `compras`;
TRUNCATE TABLE `pedidos`;
TRUNCATE TABLE `detalle_ventas`;
TRUNCATE TABLE `ventas`;
TRUNCATE TABLE `caja_egresos`;
TRUNCATE TABLE `caja`;
TRUNCATE TABLE `clientes`;
TRUNCATE TABLE `proveedores`;

-- Cliente genérico para ventas sin cliente identificado (el POS lo usa como "Cliente General")
INSERT INTO `clientes` (`id`, `nombre`, `documento_tipo`, `documento_numero`, `consentimiento_datos`) VALUES (1, 'Cliente General', 'DNI', '00000000', 0);

-- Las ventas nuevas quedan rotuladas como reales
UPDATE `configuracion` SET `valor` = 'real' WHERE `clave` = 'origen_ventas_nuevas';

-- ---- Opcional: vaciar también los maestros (luego hay que recrear usuarios y productos) ----
-- TRUNCATE TABLE `productos`;
-- TRUNCATE TABLE `categorias`;
-- TRUNCATE TABLE `configuracion`;
-- TRUNCATE TABLE `usuarios`;
-- TRUNCATE TABLE `roles`;

SET FOREIGN_KEY_CHECKS = 1;

-- Comprobación
SELECT (SELECT COUNT(*) FROM ventas) AS ventas, (SELECT COUNT(*) FROM clientes) AS clientes,
       (SELECT COUNT(*) FROM productos) AS productos, (SELECT COUNT(*) FROM usuarios) AS usuarios,
       (SELECT valor FROM configuracion WHERE clave = 'origen_ventas_nuevas') AS origen_ventas_nuevas;
