# Carbon · Auditoría manual en Antigravity

Abre el proyecto en Antigravity al cierre del flujo. Selecciona Carbon y usa este checklist para una revisión defensiva del código y la configuración.

- [ ] **Inyecciones.** Revisa consultas, comandos y plantillas. Comprueba que las consultas estén parametrizadas, que los procesos reciban argumentos separados y que la salida se escape según el contexto.
- [ ] **Validación de entradas.** Revisa las fronteras de confianza. Comprueba tipos, tamaños, formatos, listas de valores permitidos y permisos antes de usar datos externos.
- [ ] **Credenciales.** Revisa código, configuración, registros e historial en busca de secretos expuestos. Registra la ubicación sin copiar valores e indica si corresponde rotación.
- [ ] **Dependencias.** Revisa versiones, archivos de bloqueo y avisos oficiales. Identifica las dependencias afectadas y las versiones corregidas.
- [ ] **Errores.** Comprueba que las respuestas externas omitan detalles internos y que los registros sean útiles sin exponer secretos ni datos personales.

Por cada hallazgo, registra gravedad, archivo y línea, evidencia, impacto y corrección recomendada. Deja constancia de los controles que no pudiste verificar.
