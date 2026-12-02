const router = require('express').Router();
const c = require('../controllers/configuracionController');
const auth = require('../middlewares/auth');
const checkRole = require('../middlewares/checkRole');
router.get('/', auth, c.getAll);
router.put('/', auth, checkRole('administrador'), c.update); // solo el administrador cambia la configuración
module.exports = router;
