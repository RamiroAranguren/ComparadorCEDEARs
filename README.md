# Comparador de carteras CEDEARs · v0.3

Aplicación Streamlit independiente del Pack Quant Selection. Uso local o despliegue privado. No contiene movimientos de clientes ni claves.

## Publicación

Entrar en https://share.streamlit.io/ con GitHub. Crear app con repositorio RamiroAranguren/ComparadorCEDEARs, rama main, archivo app.py y Python 3.12. En Advanced settings / Secrets configurar RAVA_API_KEY y, opcionalmente, TIINGO_API_KEY. No subir claves a GitHub. Sin Rava se puede importar un histórico CSV/XLSX con columnas fecha,MEP,SPY,RSP. Elegir subdominio disponible, desplegar e invitar sólo a asesores autorizados. Revisar licencias de proveedores y autorización interna antes del uso profesional.

## Uso

Cargar Excel Balanz completo. Cargar tenencia CSV/XLSX con ticker,nominales,precio_ars o pegar en tabla. Confirmar tickers CEDEAR, incluidos los vendidos. Elegir fecha de cierre común a la tenencia y benchmarks. Calcular y descargar auditoría. Las capturas requieren transcripción.

## Convenciones

Importes netos consolidados por boleto, cantidades contadas una sola vez. MEP a fecha de concertación, dólares MEP/cable/CV7000 equivalentes nominalmente. Último cierre anterior hasta 7 días con advertencia; revisar feriados y faltantes. Fecha final exacta obligatoria. Dividendos en acciones ajustan cantidades, no flujos. Dividendos netos reales tratados como distribuciones. ETFs con retorno total bruto y fracciones sintéticas. Flujos replicados: simular compras/ventas reales. Buy & Hold: ventas generan caja disponible; retiros imputados hasta agotar caja, opcionalmente; compras utilizan caja antes de nuevos aportes. Orden diario ventas, retiros, compras. La atribución de retiros es una hipótesis, no seguimiento real del dinero. Comisiones hipotéticas opcionales. Comparación por resultado económico, XIRR cuando existe raíz única. Sin volatilidad histórica de la cartera.

## Pruebas y privacidad

python -m pip install -r requirements.txt
python -m unittest -v test_engine.py
python -m streamlit run app.py

Motor probado con series sintéticas; integración real de APIs y web pendientes de validación. Rava API requiere comprobar contrato y credenciales. Yahoo Finance / Tiingo usan cierre ajustado; contrastar rendimientos con fuente independiente. No hay base histórica persistente. Los archivos se procesan en servidor por sesión; no se almacenan deliberadamente. No subir movimientos, tenencias, auditorías ni claves al repositorio. Usar sólo archivos anonimizados y entorno autorizado por Balanz.

## Piloto web v0.3
El modo Demostración no utiliza Internet ni datos reales. Verificar conexiones desde la barra lateral (sin necesidad de cargar archivos). Si Yahoo falla y TIINGO_API_KEY está disponible, se usa Tiingo y se registra la fuente. Rava requiere RAVA_API_KEY; sin ella se puede importar el histórico. La configuración de Secrets corresponde al administrador, no al asesor. No se han validado aún las API en el entorno Streamlit.

## v0.4 — MEP centralizado y pantalla única
Sin barra lateral ni configuración por asesor. Comisión fija 0,50% por lado, sin IVA adicional, sobre el nominal operado. Retiros imputados según la regla previa. Serie Refinitiv suministrada por el administrador: 1.688 filas, 02/01/2020–09/12/2026, en data/mep_refinitiv.csv. Conservar privada y confirmar autorización de licencia antes de distribuir a asesores. Para fechas posteriores, ArgentinaDatos bolsa (promedio compra/venta) se incorpora únicamente tras control de al menos 10 fechas en común, mediana de diferencia absoluta <=1% y máxima <=3% en las últimas 20 observaciones de los últimos 45 días. No reemplaza Refinitiv ni rellena huecos artificialmente; la fecha final debe existir. Umbrales provisionales de control, pendientes de validar con datos reales de ambas fuentes. SPY/RSP Yahoo Finance con Tiingo opcional como respaldo configurado por administrador. Se requiere validar fuentes y licencia para uso profesional. Captura directa todavía pendiente.

## v0.5 — Capturas Balanz
Seleccionar Pegar captura (Chrome/Edge, permiso portapapeles) o Subir imagen PNG/JPG. Recortar únicamente filas CEDEAR con las cinco columnas en orden (ticker, descripción, cantidad, bloqueados, precio ARS). OCR Tesseract local al servidor, sin API externa; paquetes del sistema en packages.txt. No se guarda imagen deliberadamente fuera de sesión. Las sugerencias de ticker usan distancia de edición 1 y coincidencia única con movimientos. Confirmación manual de precios y conciliación de nominales obligatorias. Tabla/Excel siempre disponible. No se incluyen capturas reales en repositorio. Probar despliegue y distintos tamaños de captura antes de uso piloto.

## v0.6 — Análisis por período
Dos modalidades reales: desde el inicio de la inversión o desde una fecha específica. Se toman tenencias al cierre inicial y final, y movimientos de concertación en (inicio, fin]. El archivo completo se filtra por fecha; para períodos sin movimientos se permite declarar explícitamente que no hubo operaciones ni distribuciones. Conciliación: nominales iniciales + movimientos = finales. Se considera el valor inicial USD MEP como inversión ya constituida en los cinco escenarios, sin comisión inicial; 0,50% en operaciones hipotéticas posteriores. TIR, atribución y auditoría incluyen el capital inicial. Ambas fechas requieren cotizaciones MEP y ETF exactas. Capturas independientes con revisión manual; se permiten tenencias vacías declaradas. Se retira el modo demostración de la web; sus datos sintéticos se conservan únicamente para pruebas internas. La imputación de retiros y ventas mantiene las hipótesis de versiones anteriores.

## v0.7 — Persistencia de entradas y organización
Las fechas y los movimientos no forman parte de las claves de las tenencias. Cada sección conserva su tabla editada, captura y fuente en memoria de la sesión. Un cambio de modo puede ocultar la tenencia inicial, pero no descarta sus datos. Los errores de fechas, archivos y conciliación se validan sin interrumpir el renderizado de las demás entradas. Cambiar una fecha o los datos invalida los resultados y requiere reconfirmar la correspondencia de los precios. Los casos sin posiciones y sin movimientos se encuentran en Opciones especiales. Nuevo análisis borra la sesión; Borrar solamente esta tenencia actúa sobre su sección. No se promete conservar datos tras recargar/cerrar la pestaña o reiniciar el servidor. No se cambió el motor financiero.

## v0.8
Identificación automática de CEDEARs negociados por coincidencia exacta con símbolos BYMA en tablas públicas de Comafi y Caja de Valores (cache 6 horas). Se mantienen revisión manual de desconocidos y exclusión de coincidencias incorrectas. No se eliminan sufijos D/C: los símbolos históricos, bajas y especies en otra moneda requieren revisión. Se registra la clasificación en la auditoría. Ningún dato de clientes se envía a los emisores. Si fallan los padrones, se advierte y queda la revisión manual. No se cambió el motor financiero.

## v0.9 — Resumen comercial e informe PDF
Vista de resultados con capital neto, tenencia final, resultado económico, TIR del período, gráfico de ganancias/pérdidas, diferencias desde la perspectiva cartera real menos benchmark y mayores contribuciones positivas/negativas. TIR del período se calcula directamente con los flujos y el horizonte efectivo de cada estrategia, evitando los límites de búsqueda de la TIR anualizada en períodos breves. N/D si no existe raíz identificada. Detalle y auditoría permanecen disponibles. PDF A4 anónimo generado en memoria, sin persistir datos de clientes. No se modifica el motor financiero ni el clasificador de CEDEARs; padrón maestro y actualización de mercado quedan pendientes.

## v1.0 — Padrón BYMA local y simplificación
Padrón suministrado por el administrador: CEDEARs Negociables en BYMA, actualizado 30/11/2026. 454 registros, 453 símbolos únicos; XLU duplicado en el documento original. Se usa el código BYMA exacto sin inferir sufijos D/C ni unificar cambios históricos. Selector único de CEDEARs adicionales, preseleccionado según padrón; las tenencias son obligatorias. Sin confirmación adicional; cálculo habilitado tras conciliación y validación de entradas, cotizaciones exactas se comprueban al calcular. PDF sin marca, rendimiento del período y comparación por identidad de estrategia, con resultado del benchmark y diferencial separados. Motor financiero intacto. No se agregaron cotizaciones MEP ni cambios de símbolos históricos.

## v1.1 — Retoques UX
Estados visuales de carga y progreso, textos breves, confirmación de borrado al iniciar nuevo análisis, cálculo deshabilitado en validaciones fallidas y colores semánticos según ganancia/pérdida (también en diferenciales y contribuciones). Datos, clasificación, motor, PDF y auditoría sin cambios de cálculo. Los estados verdes indican datos cargados o conciliados, no validan cotizaciones de mercado ni la exactitud de OCR. Verificar renderizado final en Streamlit.

## v1.2 — Inclusión determinista de CEDEARs sin tenencia
Todos los símbolos del padrón presentes en boletos o dividendos del período se incluyen en el motor por defecto, de forma independiente de los valores iniciales de widgets. Las tenencias son obligatorias; solo una exclusión explícita puede retirar un CEDEAR adicional reconocido. Las opciones manuales se acotan al archivo, fechas y universo de símbolos. Se muestra la lista de CEDEARs adicionales reconocidos y los vendidos totalmente incluidos tras conciliar. Auditoría registra el criterio de inclusión. No se cambian los cálculos, el padrón ni las fuentes. Pruebas de selección, flujos económicos de ventas completas en ambos modos y reruns de Streamlit.

## v1.3 — Rendimientos de todas las estrategias
La tabla comercial y las tarjetas del PDF muestran el rendimiento del período de cada benchmark, sin anualizar y calculado a partir de sus propios flujos, junto a la ganancia USD y diferencial de cartera real. Se conserva la asociación explícita por estrategia. El motor financiero y la fuente de MEP permanecen sin cambios. Se añade una comprobación externa no bloqueante del primer cierre posterior al histórico Refinitiv, sin enviar datos de clientes.

## v1.4 — Cierre MEP aprobado y arranque
Se conserva Refinitiv hasta 09/12/2026. Los cierres posteriores se agregan exclusivamente a data/mep_byma.csv (fecha ISO, MEP ARS/USD) después de aprobación del administrador y con derechos de uso aplicables. No se consulta ArgentinaDatos. No se sobrescriben fechas históricas. La fecha predeterminada es el último cierre aprobado dentro de las ruedas cerradas; las fechas sin cotización se señalan antes de calcular. Se separa la función de tabla comercial en performance.py para evitar dependencia de un nuevo símbolo de reporting.py durante el despliegue y se prueba el arranque real de Streamlit. ETF, motor y catálogo intactos.
