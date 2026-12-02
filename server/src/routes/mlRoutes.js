const router = require('express').Router();
const c = require('../controllers/mlController');
const auth = require('../middlewares/auth');
const checkRole = require('../middlewares/checkRole');

router.get('/estado', auth, c.getEstado);
router.post('/prediccion', auth, checkRole('administrador', 'cajero'), c.postPrediccion);
router.get('/compra-sugerida', auth, checkRole('administrador', 'cajero'), c.getCompraSugerida);
router.get('/predicciones', auth, checkRole('administrador'), c.getPredicciones);
router.get('/dataset.csv', auth, checkRole('administrador'), c.getDataset);
router.get('/registros-reales.csv', auth, checkRole('administrador'), c.getRegistrosReales);

module.exports = router;
