# V132 — registro de evidencia física y deuda de aceptación

Fuente: usuario informó instalación de V132 en su Xiaomi Pad 7 y aportó cinco
capturas en la conversación de aceptación. Este registro conserva solo
observaciones técnicas no personales. No incluye fotografías ni credenciales.

| Prueba | Estado de evidencia | Observación |
|---|---|---|
| P01–P03 | USER_REPORTED_OK | Usuario informa punto 1 todo en orden; no hay verificación independiente de archivos ni hashes del dispositivo. |
| P04 | OBSERVED | Núcleo residente y sesión local observados; ciclos nativos 5 y 6. |
| P05 | PARTIAL | Avance de ciclo 5 a 6, cero interrupciones; duración exacta entre muestras no certificada. |
| P06 | OBSERVED | Ocho contadores de necesidades cognitivas presentes en Misiones; usuario no encontró el acceso de forma intuitiva. |
| P07 | OBSERVED | Recibo curricular 1/4 a 4/4 y cero llamadas al modelo. |
| P08 | NOT_CONFIRMED | No hay comparación inequívoca del contador antes y después. |
| P09 | PARTIAL | Aviso de lección ya evaluada; sin comparación inequívoca de contador. |
| P10–P16 | NOT_CONFIRMED | No declarar retención física, segundo currículo, chat, permisos, reinicio ni recuperación semántica aprobados sin evidencia. |

Recursos observados: RAM disponible 2831 MiB, batería 87%, temperatura
de batería 31 C, almacenamiento libre 186 GiB. No confundir temperatura de
batería con temperatura de GPU o estado térmico del SoC.

Incidencias UX: control de supervisor oculto en detalles; acceso a Qualia
poco descubrible; mapa estático y JSON poco legible. V133 aborda estos
problemas sin migrar Bodega ni cambiar la ruta de chat habitual.

# V133 — protocolo de aceptación física incremental

Candidato de fuente exacta: 7dfaa08a928db43f09c84678d8676bb1bcb6c9ea.
Certificación firmada en https://github.com/WatabooColosus/triadees/actions/runs/47732440890.
Todos los siguientes resultados son NOT_RUN. Ejecutar solo si se publica
la APK firmada android-native-v133 y el actualizador oficial la ofrece.

| ID | Acción | Evidencia esperada |
|---|---|---|
| U01 | Actualizar sin desinstalar | Versión 133; sesión, conversaciones y modelos anteriores conservados. |
| U02 | Abrir Inicio | Supervisor visible sin desplegar detalles; nueve órganos accesibles. |
| U03 | Abrir cada órgano | Pantalla correspondiente, acceso a Inicio, texto legible sin desplazamiento horizontal. |
| U04 | Girar tablet | Navegación y controles siguen utilizables en ambas orientaciones. |
| U05 | Abrir Qualia | Ocho indicadores; guion en lugar de cero cuando no hay muestra válida. |
| U06 | Abrir Formación | Lecciones revisadas de V132 conservadas; repetición rechazada. |
| U07 | Abrir Central | Consultar «¿cuadrado es un tipo de cuadrilatero?» si geometría fue revisada; respaldo esperado por conocimiento curricular, no por Qwen. |
| U08 | Control negativo | «¿triangulo es un tipo de cuadrado?» debe quedar desconocida, no afirmarse como falsa sin prueba. |
| U09 | Control ambiguo | «¿cuadrado es un cuadrilatero?» debe informar no interpretable en el alcance actual. |
| U10 | Abrir Blood | Muestra de motor compartido; no implica modelo residente ni GPU. |
| U11 | Detener vigilancia desde Inicio | Se eliminan estados de muestra residente al actualizar el snapshot; no autorizar nueva consulta simbólica. |
| U12 | Activar vigilancia | Regresa latido, incrementa ciclo y se conservan las lecciones. |
| U13 | Reiniciar dispositivo y recuperar sesión normal | Se conserva currículo; consulta U07 vuelve a obtener respaldo; sin bypass de autenticación. |
| U14 | Abrir Laboratorio y Misiones | Pruebas sintéticas separadas de operación residente. |
| U15 | Verificar chat y Bodega | Ruta anterior y datos personales intactos; sin migración implícita. |

No repetir formación innecesariamente. No borrar datos, no instalar debug,
no forzar permisos, ni probar APK experimental de Blood. El resultado de
U07 depende de que el usuario haya completado la lección de geometría y de
la gramática de consulta soportada. Registrar versión, módulo, resultado
y capturas recortadas sin conversaciones, credenciales o datos personales.
