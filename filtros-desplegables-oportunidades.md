# Filtros (desplegables) para oportunidades de financiación

> **Snapshot fechado del índice (2026-12-11).** No editar a mano: si reconstruyes
> el índice, vuelve a generarlo. Las cifras son de ese build y no deben mezclarse
> con las del build local anterior; ver
> [`docs/README.md` § Index snapshots](docs/README.md#index-snapshots-dated-numbers).

Catálogo de valores para los desplegables del buscador, extraído del índice vectorial real.

| Dato | Valor |
| --- | --- |
| Índice | `data/rag_index` (Chroma) |
| Oportunidades | 22.048 |
| Chunks | 31.561 |
| `metadata_version` | 2 |
| Modelo de embedding | `nvidia/nemotron-3.5-embed-1b:free` |
| Fecha del índice | 2026-12-11 |

> **Recuentos por oportunidad**, deduplicados por `opportunity_id`. El índice guarda varios chunks por oportunidad, así que los totales de Chroma por campo son mayores: no los uses para mostrar "N oportunidades".

## Resumen

| # | Desplegable | Campo de metadata | Filtro | Opciones |
| --- | --- | --- | --- | --- |
| 1 | Ámbito | `country` | `where` exacto | 3 |
| 2 | Sector | `sector_1..30` / `sectors` | `$or` slots o `contains_any` | 17 + Otros |
| 3 | Beneficiario | `beneficiary_1..11` / `beneficiaries` | `$or` slots o `contains_any` | 7 + sin dato |
| 4 | Tipo de ayuda | `opportunity_type_norm` | `where` exacto / `$in` | 15 + EU |
| 5 | Estado | `status`, `is_upcoming` | `where` exacto / `$in` | 5 |
| 6 | Importe | `amount_value` | `$gte` / `$lte` | 6 |
| 7 | Plazo | `deadline_ordinal` | `$gte` / `$lte` | 6 |
| 8 | Ubicación | `location_1..12` | `$or` slots | 94 |

## 1. Ámbito

Campo: `country` · filtro exacto `{"country": "ES"}` o multi-selección `{"country": {"$in": ["ES", "FR"]}}`.

| Etiqueta | Valor | Oportunidades |
| --- | --- | --- |
| ES | `ES` | 19.523 |
| FR | `FR` | 2.277 |
| EU | `EU` | 248 |

> El parquet solo trae `country` relleno para Francia; `dataset.py` lo deriva del `source` para BDNS (`ES`) y EU (`EU`). Los valores del índice ya están completos.

## 2. Sector

Campo: `sector_1..30` (valores normalizados, sin acentos) o `sectors` (texto unido por `|`).

### 2.1. Opciones recomendadas (17 + Otros)

Etiquetas canónicas de `_SECTOR_RULES`, filtradas con `contains_any` sobre `sectors`.
Una oportunidad puede aparecer en varios sectores, así que la suma supera el total.

| Etiqueta | Oportunidades |
| --- | --- |
| IA/tecnología | 509 |
| digitalización/tecnología | 249 |
| agricultura/agro | 930 |
| cultura/arte | 4.704 |
| salud/servicios sociales | 2.677 |
| educación/formación | 3.162 |
| construcción/vivienda | 1.474 |
| hostelería/turismo | 401 |
| comercio | 769 |
| transporte/logística | 507 |
| energía/sostenibilidad | 195 |
| industria | 236 |
| empleo | 186 |
| investigación/innovación | 665 |
| medio ambiente | 263 |
| deporte | 4.724 |
| audiovisual | 325 |

| Etiqueta | Oportunidades | Nota |
| --- | --- | --- |
| Otros / sin clasificar | 7.021 | UI: sin filtro de sector, o complemento de los 17 |

- Con sector asignado que **no** cae en ningún bucket: **6.746**.
- Sin `sectors` en absoluto: **275** (los 248 de EU no tienen sector).

### 2.2. Valores crudos completos (352)

Ordenados por frecuencia. Los de España son CNAE; los de Francia son *thèmes d'aide* (no sectores), por eso no encajan en los 17 buckets.

#### España (`bdns`) — 289 valores

| Valor crudo | Oportunidades |
| --- | --- |
| ACTIVIDADES ARTÍSTICAS, DEPORTIVAS Y DE ENTRETENIMIENTO | 3.183 |
| OTROS SERVICIOS | 2.102 |
| EDUCACIÓN | 2.009 |
| ACTIVIDADES SANITARIAS Y DE SERVICIOS SOCIALES | 1.674 |
| Actividades de bibliotecas, archivos, museos y otras actividades culturales | 940 |
| Actividades deportivas | 913 |
| Administración pública y de la política económica, social y medioambiental | 657 |
| Actividades deportivas, recreativas y de entretenimiento | 627 |
| AGRICULTURA, GANADERÍA, SILVICULTURA Y PESCA | 616 |
| Actividades asociativas | 585 |
| Actividades de creación artística y artes escénicas | 542 |
| COMERCIO AL POR MAYOR Y AL POR MENOR | 520 |
| Otras actividades asociativas | 496 |
| CONSTRUCCIÓN | 422 |
| Actividades de servicios sociales sin alojamiento | 415 |
| Educación | 412 |
| HOSTELERÍA | 401 |
| TRANSPORTE Y ALMACENAMIENTO | 379 |
| ACTIVIDADES ADMINISTRATIVAS Y SERVICIOS AUXILIARES | 361 |
| ADMINISTRACIÓN PÚBLICA Y DEFENSA; SEGURIDAD SOCIAL OBLIGATORIA | 360 |
| Otras actividades de servicios sociales sin alojamiento | 336 |
| ACTIVIDADES PROFESIONALES, CIENTÍFICAS Y TÉCNICAS | 326 |
| INDUSTRIA MANUFACTURERA | 236 |
| Otras actividades recreativas y de entretenimiento | 233 |
| Prestación de servicios a la comunidad en general | 233 |
| ACTIVIDADES DE EDICIÓN, RADIODIFUSIÓN Y PRODUCCIÓN Y DISTRIBUCIÓN DE CONTENIDOS | 232 |
| Educación terciaria | 226 |
| ORGANISMOS EXTRATERRITORIALES | 215 |
| TELECOMUNICACIONES, PROGRAMACIÓN INFORMÁTICA, CONSULTORÍA, INFRAESTRUCTURA INFORMÁTICA Y OTROS SERVICIOS DE INFORMACIÓN | 214 |
| SUMINISTRO DE AGUA, ACTIVIDADES DE SANEAMIENTO, GESTIÓN DE RESIDUOS Y DESCONTAMINACIÓN | 200 |
| ACTIVIDADES INMOBILIARIAS | 198 |
| Investigación y desarrollo | 193 |
| Actividades auxiliares a la educación | 187 |
| Actividades relacionadas con el empleo | 184 |
| SUMINISTRO DE ENERGIA ELECTRICA, GAS, VAPOR Y AIRE ACONDICIONADO | 177 |
| Agricultura, ganadería, caza y servicios relacionados con las mismas | 173 |
| Comercio al por menor | 170 |
| Otra educación | 170 |
| Construcción de otros proyectos de ingeniería civil | 164 |
| INDUSTRIAS EXTRACTIVAS | 156 |
| Actividades de organizaciones y organismos extraterritoriales | 144 |
| ACTIVIDADES FINANCIERAS Y DE SEGUROS | 142 |
| ACTIVIDADES DE LOS HOGARES COMO EMPLEADORES Y COMO PRODUCTORES DE BIENES Y SERVICIOS NO DIFERENCIADOS PARA USO PROPIO | 112 |
| Actividades de servicios sociales sin alojamiento para personas mayores o con discapacidad | 105 |
| Otras actividades de construcción especializada | 100 |
| Actividades de organizaciones empresariales, profesionales y patronales | 97 |
| Otras actividades sanitarias | 97 |
| Educación secundaria y educación postsecundaria no terciaria | 87 |
| Educación primaria | 86 |
| Actividades de apoyo a la agricultura, a la ganadería y de preparación posterior a la cosecha | 85 |
| Administración pública y defensa; seguridad social obligatoria | 84 |
| Otro transporte terrestre de pasajeros | 73 |
| Alojamientos turísticos y otros alojamientos de corta estancia | 72 |
| Educación preprimaria | 65 |
| Organización de convenciones y ferias de muestras | 61 |
| Otras actividades profesionales, científicas y técnicas | 58 |
| Actividades sanitarias | 57 |
| Conservación, restauración y otras actividades de apoyo al patrimonio cultural | 57 |
| Servicios de investigación y seguridad | 56 |
| Actividades de creación artística | 54 |
| Actividades sindicales | 49 |
| Servicios personales | 48 |
| Comercio al por mayor | 42 |
| Industria alimentaria | 42 |
| Captación, depuración y distribución de agua | 41 |
| Producción ganadera | 36 |
| Otras actividades de apoyo a las empresas n.c.o.p. | 34 |
| Fabricación de maquinaria y equipo n.c.o.p. | 33 |
| Industria textil | 33 |
| Transporte terrestre y por tubería | 32 |
| Acabado de edificios | 31 |
| Actividades de apoyo a la creación artística y a las artes escénicas | 30 |
| Construcción de edificios | 29 |
| Fabricación de material y equipo eléctrico | 28 |
| Fabricación de productos metálicos, excepto maquinaria y equipo | 28 |
| Fabricación de productos de caucho y plásticos | 27 |
| Otras industrias manufactureras | 27 |
| Confección de prendas de vestir | 26 |
| Fabricación de muebles | 26 |
| Industria del cuero y productos relacionados de otros materiales | 26 |
| Actividades de agencias de viajes, operadores turísticos, servicios de reservas y actividades relacionadas | 24 |
| Actividades de construcción especializada | 24 |
| Fabricación de bebidas | 24 |
| Actividades jurídicas | 23 |
| Comercio al por menor no especializado | 23 |
| Investigación y desarrollo experimental en ciencias sociales y humanidades | 23 |
| Otras actividades de asistencia en establecimientos residenciales | 23 |
| Ingeniería civil | 22 |
| Pesca y acuicultura | 21 |
| Restaurantes y puestos de comidas | 20 |
| Fabricación de otros productos minerales no metálicos | 19 |
| Producción cinematográfica, de vídeo y de programas de televisión, grabación de sonido y edición musical | 19 |
| Servicios técnicos de arquitectura e ingeniería; ensayos y análisis técnicos | 19 |
| Artes gráficas y reproducción de soportes grabados | 18 |
| Comercio al por menor de vehículos de motor, motocicletas y sus repuestos y accesorios | 18 |
| Fabricación de vehículos de motor, remolques y semirremolques | 18 |
| Metalurgia | 18 |
| Servicios de comidas y bebidas | 18 |
| Silvicultura y explotación forestal | 18 |
| Asistencia en establecimientos residenciales | 17 |
| Caza, captura de animales y servicios relacionados | 17 |
| Reparación, mantenimiento e instalación de maquinaria y equipos | 17 |
| Comercio al por menor de productos alimenticios, bebidas y tabaco | 16 |
| Instalaciones eléctricas, de fontanería y otras instalaciones en obras de construcción | 16 |
| Investigación y desarrollo experimental en ciencias naturales y técnicas | 16 |
| Servicios técnicos de arquitectura e ingeniería y otras actividades relacionadas con el asesoramiento técnico | 16 |
| Suministro de energía eléctrica, gas, vapor y aire acondicionado | 16 |
| Actividades de bibliotecas y archivos | 15 |
| Edición de libros, periódicos y otras actividades editoriales, excepto la edición de programas informáticos | 15 |
| Pesca | 15 |
| Programación, consultoría y otras actividades relacionadas con la informática | 15 |
| Actividades de programación, radiodifusión, agencias de noticias y otras actividades de distribución de contenidos | 14 |
| Actividades de servicios de intermediación para el comercio al por menor | 14 |
| Fabricación de otro material de transporte | 14 |
| Fabricación de productos informáticos, electrónicos y ópticos | 14 |
| Otras actividades profesionales, científicas y técnicas n.c.o.p. | 14 |
| Otros servicios personales | 14 |
| Servicios de alojamiento | 14 |
| Servicios de apoyo a la silvicultura | 14 |
| Actividades de descontaminación y otros servicios de gestión de residuos | 13 |
| Intermediarios del comercio al por mayor | 13 |
| Silvicultura y otras actividades forestales | 13 |
| Construcción de carreteras y vías férreas | 12 |
| Industria química | 12 |
| Servicios a edificios y actividades de jardinería | 12 |
| Actividades de apoyo a las industrias extractivas | 11 |
| Actividades de recogida, tratamiento y eliminación de residuos | 11 |
| Asistencia en establecimientos residenciales para personas que padecen una enfermedad mental o una drogodependencia o que han recibido un diagnóstico al respecto | 11 |
| Comercio al por menor de artículos culturales y recreativos | 11 |
| Telecomunicaciones | 11 |
| Asistencia en establecimientos residenciales para personas mayores o con discapacidad física | 10 |
| Infraestructura informática, tratamiento de datos, alojamiento de datos y otras actividades de servicios de información | 10 |
| Otras actividades de consultoría de gestión empresarial | 10 |
| Servicios integrales a edificios e instalaciones | 10 |
| Actividades cinematográficas, de vídeo y de programas de televisión | 9 |
| Actividades de alquiler | 9 |
| Actividades de intermediación para el transporte | 9 |
| Comercio al por menor de otros artículos, excepto vehículos de motor y motocicletas | 9 |
| Industria de la madera y del corcho, excepto muebles; cestería y espartería | 9 |
| Recogida y tratamiento de aguas residuales | 9 |
| Actividades de agencias de viajes y operadores turísticos | 8 |
| Actividades de publicidad, estudios de mercado y relaciones públicas | 8 |
| Actividades veterinarias | 8 |
| Coquerías y refino de petróleo | 8 |
| Edición | 8 |
| Fabricación de productos farmacéuticos | 8 |
| Industria del papel | 8 |
| Otros alojamientos | 8 |
| Transporte de pasajeros por ferrocarril | 8 |
| Actividades de diseño especializado | 7 |
| Actividades de los hogares como productores de bienes y servicios para uso propio | 7 |
| Actividades de portales de búsqueda en la web y otras actividades de servicios de información | 7 |
| Explotación de la madera | 7 |
| Reparación y mantenimiento de ordenadores, artículos personales y enseres domésticos y vehículos de motor y motocicletas | 7 |
| Actividades administrativas de oficina y otras actividades auxiliares a las empresas | 6 |
| Actividades de grabación de sonido y edición musical | 6 |
| Actividades de intermediación para servicios de apoyo a las empresas n.c.o.p. | 6 |
| Actividades de las sedes centrales y consultoría de gestión empresarial | 6 |
| Actividades de museos, colecciones de arte, sitios históricos y monumentos | 6 |
| Alquiler de bienes inmobiliarios por cuenta propia | 6 |
| Comercio al por mayor de productos alimenticios, bebidas y tabaco | 6 |
| Comercio al por mayor no especializado | 6 |
| Industrias manufactureras n.c.o.p. | 6 |
| Otros servicios de reservas y actividades relacionadas con los mismos | 6 |
| Servicios de catering y otros servicios de comidas | 6 |
| Actividades de construcción especializada en ingeniería civil | 5 |
| Actividades de intermediación para reparación y mantenimiento de ordenadores, artículos personales y enseres domésticos y vehículos de motor y motocicletas | 5 |
| Actividades de intermediación para servicios personales | 5 |
| Actividades de limpieza | 5 |
| Actividades inmobiliarias | 5 |
| Comercio al por menor de equipos para las tecnologías de la información y las comunicaciones | 5 |
| Comercio al por menor de otros artículos de uso doméstico | 5 |
| Depósito, almacenamiento y actividades auxiliares del transporte | 5 |
| Hoteles y alojamientos similares | 5 |
| Servicios de bebidas | 5 |
| Transporte marítimo y por vías navegables interiores | 5 |
| Actividades administrativas y auxiliares de oficina | 4 |
| Actividades de construcción especializada en la construcción de edificios | 4 |
| Acuicultura | 4 |
| Campings y aparcamientos para caravanas | 4 |
| Fabricación de otro material y equipo eléctrico | 4 |
| Fabricación de productos químicos básicos, compuestos nitrogenados, fertilizantes, plásticos y caucho sintético en formas primarias | 4 |
| Lavado y limpieza de prendas de tela y de piel | 4 |
| Otras industrias extractivas | 4 |
| Otro comercio al por mayor especializado | 4 |
| Peluquería, tratamientos de belleza, spas y actividades similares | 4 |
| Publicidad | 4 |
| Reparación y mantenimiento de vehículos de motor y motocicletas | 4 |
| Servicios de intermediación para el alquiler de bienes tangibles y de activos intangibles no financieros | 4 |
| Transporte aéreo | 4 |
| Valorización de residuos | 4 |
| Actividades auxiliares a seguros y fondos de pensiones | 3 |
| Actividades auxiliares del transporte | 3 |
| Actividades de artes escénicas | 3 |
| Actividades de contabilidad, teneduría de libros, auditoría y asesoría fiscal | 3 |
| Actividades de fotografía | 3 |
| Actividades de intermediación para servicios de construcción especializada | 3 |
| Actividades de reventa de telecomunicaciones y servicios de intermediación para telecomunicaciones | 3 |
| Actividades de telecomunicaciones por cable, inalámbricas y por satélite | 3 |
| Actividades inmobiliarias por cuenta de terceros | 3 |
| Actividades inmobiliarias por cuenta propia y promoción inmobiliaria | 3 |
| Actividades jurídicas y de contabilidad | 3 |
| Actividades postales y de mensajería | 3 |
| Artes gráficas y servicios relacionados con estas | 3 |
| Comercio al por mayor de materias primas agrarias y de animales vivos | 3 |
| Comercio al por mayor de otra maquinaria, equipos y suministros | 3 |
| Cultivos no perennes | 3 |
| Cultivos perennes | 3 |
| Eliminación de residuos sin valorización | 3 |
| Fabricación de fibras artificiales y sintéticas | 3 |
| Fabricación de motores, generadores y transformadores eléctricos, y de aparatos de distribución y control eléctrico | 3 |
| Fabricación de otro material de transporte n.c.o.p. | 3 |
| Fabricación de otros productos alimenticios | 3 |
| Fabricación de otros productos metálicos | 3 |
| Fabricación de otros productos químicos | 3 |
| Fabricación de pilas y acumuladores eléctricos | 3 |
| Industria del tabaco | 3 |
| Procesado y conservación de frutas y hortalizas | 3 |
| Producción agrícola combinada con la producción ganadera | 3 |
| Reparación y mantenimiento de efectos personales y artículos de uso doméstico | 3 |
| Servicios de intermediación para las actividades postales y de mensajería | 3 |
| Actividades auxiliares a los servicios financieros y a los seguros | 2 |
| Actividades de apoyo a la pesca y la acuicultura | 2 |
| Actividades de intermediación para los servicios de comidas y bebidas | 2 |
| Actividades de jardinería | 2 |
| Actividades de las empresas de trabajo temporal y otra provisión de recursos humanos | 2 |
| Actividades de los hogares como productores de bienes para uso propio | 2 |
| Actividades de los jardines botánicos, parques zoológicos y reservas naturales | 2 |
| Demolición y preparación de terrenos | 2 |
| Extracción de minerales metálicos | 2 |
| Fabricación de artículos de cuchillería y cubertería, herramientas y ferretería | 2 |
| Fabricación de instrumentos y suministros médicos y odontológicos | 2 |
| Fabricación de pesticidas, desinfectantes y otros productos agroquímicos | 2 |
| Fabricación de productos básicos de hierro, acero y ferroaleaciones | 2 |
| Fabricación de productos de madera, corcho, cestería y espartería | 2 |
| Fabricación de productos de panadería y pastas alimenticias | 2 |
| Fabricación de tubos, tuberías, perfiles huecos y sus accesorios, de acero | 2 |
| Otros servicios financieros, excepto seguros y fondos de pensiones | 2 |
| Otros servicios relacionados con las tecnologías de la información y la informática | 2 |
| Recogida de residuos | 2 |
| Reparación y mantenimiento de ordenadores y equipos de comunicación | 2 |
| Seguros, reaseguros y planes de pensiones, excepto seguridad social obligatoria | 2 |
| Transporte de mercancías por carretera y servicios de mudanza | 2 |
| Transporte de mercancías por ferrocarril | 2 |
| Actividades auxiliares a los servicios financieros, excepto seguros y fondos de pensiones | 1 |
| Actividades de apoyo a la extracción de petróleo y gas natural | 1 |
| Actividades de consultoría informática y gestión de instalaciones informáticas | 1 |
| Actividades de gestión de fondos | 1 |
| Actividades de intermediación de energía eléctrica y gas natural | 1 |
| Actividades de intermediación para los servicios de alojamiento | 1 |
| Actividades de juegos de azar y apuestas | 1 |
| Actividades de los hogares como empleadores de personal doméstico | 1 |
| Actividades de programación informática | 1 |
| Actividades hospitalarias | 1 |
| Actividades médicas y odontológicas | 1 |
| Aserrado y cepillado de la madera; transformación y acabado de la madera | 1 |
| Comercio al por mayor de equipos para las tecnologías de la información y las comunicaciones | 1 |
| Construcción de redes | 1 |
| Depósito y almacenamiento | 1 |
| Edición de programas informáticos | 1 |
| Extracción de antracita, hulla, y lignito | 1 |
| Extracción de crudo de petróleo y gas natural | 1 |
| Extracción de minerales metálicos no férreos | 1 |
| Extracción de piedra, arena y arcilla | 1 |
| Fabricación de aceites y grasas vegetales y animales | 1 |
| Fabricación de artículos de deporte | 1 |
| Fabricación de artículos de lavado, limpieza y abrillantamiento | 1 |
| Fabricación de artículos de papel y de cartón | 1 |
| Fabricación de cables y dispositivos de cableado | 1 |
| Fabricación de cisternas, grandes depósitos y contenedores de metal | 1 |
| Fabricación de elementos metálicos para la construcción | 1 |
| Fabricación de instrumentos de verificación de medidas y relojes | 1 |
| Fabricación de locomotoras y material ferroviario | 1 |
| Fabricación de maquinaria de uso general | 1 |
| Fabricación de otra maquinaria de uso general | 1 |
| Fabricación de productos de molinería, almidones y productos amiláceos | 1 |
| Fabricación de productos de plástico | 1 |
| Fabricación de productos lácteos y hielo comestible | 1 |
| Fabricación de vidrio y productos de vidrio | 1 |
| Industrias extractivas n.c.o.p. | 1 |
| Instalación de máquinas y equipos industriales | 1 |
| Otras actividades de telecomunicaciones | 1 |
| Procesado y conservación de pescados, crustáceos y moluscos | 1 |
| Producción de gas y distribución por tubería de combustibles gaseosos | 1 |
| Producción, transporte y distribución de energía eléctrica | 1 |
| Recolección de productos silvestres, excepto madera | 1 |
| Reparación y mantenimiento de productos metálicos, maquinaria y equipos | 1 |
| Servicios financieros, excepto seguros y fondos de pensiones | 1 |
| Tratamiento, revestimiento y mecanizado de metales | 1 |

#### Francia (`fr`) — 72 valores

| Valor crudo | Oportunidades |
| --- | --- |
| Toutes les aides | 2.246 |
| Extension, rénovation ou aménagement d'un local, d'un site | 663 |
| Construction acquisition d'un local, d'un site | 452 |
| Achat/modernisation de machines, équipements | 418 |
| Financer le lancement de son entreprise | 313 |
| Financer la reprise d'une entreprise | 296 |
| Achats TIC, technologies numériques | 288 |
| Economies d'énergie, énergies renouvelables | 269 |
| Prêts d'honneur | 264 |
| Développer l'offre, lancer de nouveaux produits | 256 |
| Renforcer la structure financière, financer la croissance | 175 |
| Acquérir, aménager un site, un local | 153 |
| Actions de promotion commerciale, communication | 137 |
| Financer ses investissements matériels | 136 |
| Gestion des déchets et économie circulaire | 122 |
| Transports, véhicules propres | 98 |
| Financement global | 94 |
| Réaliser une étude, un audit | 93 |
| Développement | 86 |
| Mettre en place un management environnemental - RSE | 84 |
| Faisabilité | 83 |
| Créer une entreprise innovante | 77 |
| Embauches, créations de poste | 75 |
| Actions collectives, réseau, groupement d'entreprises | 74 |
| Prévenir et gérer les difficultés | 58 |
| Réaliser des économies d'eau | 58 |
| Reprendre une entreprise innovante | 53 |
| Pollution de l'eau, de l'air et des sols | 52 |
| Commercialisation | 44 |
| Prévention des risques professionnels | 41 |
| Exonérations liées à l'activité | 39 |
| Formation des salariés | 37 |
| Etre conseillé et formé | 35 |
| Gestion des emplois | 35 |
| Racheter un fond de commerce | 35 |
| Etudes, conseils, expertise | 34 |
| Exonérations liées à l'implantation | 34 |
| Partenariats technologiques, projets collaboratifs | 31 |
| Innover dans les produits et technologies vertes | 30 |
| Salons, missions de prospection export | 26 |
| Acheter un fond de commerce | 25 |
| Garantir ses prêts bancaires | 24 |
| Protéger ses innovations | 24 |
| Emploi de personnes en situation de précarité | 22 |
| Etre conseillé à l'export | 22 |
| Accompagner le repreneur | 21 |
| Investissements commerciaux à l'international | 21 |
| Autres exonérations | 20 |
| Constituer le capital, réunir des investisseurs | 19 |
| Financer ses embauches | 19 |
| Connaître les exonérations fiscales | 18 |
| Investissements d'Avenir et France 2030 | 18 |
| Réductions de charges | 17 |
| Chercher des investisseurs | 15 |
| Plan de Résilience et soutien face à la crise énergétique | 15 |
| Recruter, renforcer l'équipe | 13 |
| Créer une fonction export | 11 |
| Se prémunir contre les risques export | 11 |
| Exonérations et crédits d'impôt | 10 |
| Moderniser, mettre aux normes les équipements | 10 |
| Difficultés économiques impactant l'emploi | 9 |
| Accueil de stagiaires et doctorants | 8 |
| Apprentissage, contrat de professionnalisation | 8 |
| Formation du dirigeant | 8 |
| Faire auditer, évaluer l'entreprise | 7 |
| Projets internationaux de R&D | 7 |
| Reprendre une entreprise en difficulté | 7 |
| Bénéficier de l'ACRE et d'aides sociales | 5 |
| Bourses et concours | 3 |
| Bénéficier d'exonérations fiscales et sociales | 3 |
| Groupement d'employeurs | 3 |
| Projets collaboratifs des pôles de compétitivité | 1 |

#### Unión Europea (`eu`) — 0 valores

_Sin valores._

## 3. Beneficiario

Campo: `beneficiary_1..11` o `beneficiaries`. Etiquetas canónicas de `_BENEFICIARY_RULES`.

### 3.1. Opciones recomendadas

| Etiqueta | Oportunidades |
| --- | --- |
| pyme | 4.023 |
| persona física/autónomo | 6.288 |
| gran empresa | 1.109 |
| asociación/fundación | 14.872 |
| administración local | 282 |
| artesanía | 1.661 |
| economía social | 653 |

| Etiqueta | Oportunidades |
| --- | --- |
| Sin dato | 250 |

> La etiqueta `asociación/fundación` cubre en realidad `PERSONAS JURÍDICAS QUE NO DESARROLLAN ACTIVIDAD ECONÓMICA` (asociaciones, fundaciones, ONG…). Renómbrala en la UI.

### 3.2. Valores crudos completos (21)

#### España (`bdns`) — 4 valores

| Valor crudo | Oportunidades |
| --- | --- |
| PERSONAS JURÍDICAS QUE NO DESARROLLAN ACTIVIDAD ECONÓMICA | 14.872 |
| PERSONAS FÍSICAS QUE NO DESARROLLAN ACTIVIDAD ECONÓMICA | 3.775 |
| PYME Y PERSONAS FÍSICAS QUE DESARROLLAN ACTIVIDAD ECONÓMICA | 2.263 |
| GRAN EMPRESA | 558 |

#### Francia (`fr`) — 17 valores

| Valor crudo | Oportunidades |
| --- | --- |
| PME tous secteurs | 1.760 |
| Métiers d'art | 1.418 |
| Artisanat - Bâtiment | 1.359 |
| Industrie | 1.358 |
| Artisanat | 1.242 |
| Agro-alimentaire | 1.211 |
| Artisanat - Services | 1.126 |
| Artisanat - Alimentation | 1.100 |
| Artisanat - Fabrication | 1.070 |
| Hôtellerie-Restauration-Tourisme | 999 |
| Commerce de proximité | 978 |
| Autres services, professions libérales | 812 |
| Economie Sociale et Solidaire | 653 |
| ETI et grande entreprise | 551 |
| Culture-Médias | 487 |
| Collectivités territoriales* | 282 |
| Organisme d'accompagnement* | 15 |

## 4. Tipo de ayuda

Campo: `opportunity_type_norm` · `{"opportunity_type_norm": {"$in": [...]}}`.

### 4.1. Opciones (valores normalizados exactos)

| Etiqueta | Valor en el índice | Oportunidades |
| --- | --- | --- |
| concesion directa instrumental | `concesion directa instrumental` | 14.028 |
| concurrencia competitiva canonica | `concurrencia competitiva canonica` | 4.703 |
| subvention | `subvention` | 1.537 |
| concesion directa canonica | `concesion directa canonica` | 792 |
| pret d honneur | `pret d honneur` | 262 |
| pret | `pret` | 105 |
| avance remboursable | `avance remboursable` | 91 |
| allegement fiscal | `allegement fiscal` | 90 |
| garantie | `garantie` | 51 |
| appel a projet | `appel a projet` | 50 |
| participation en capital | `participation en capital` | 34 |
| aide | `aide` | 33 |
| exoneration de charges sociales | `exoneration de charges sociales` | 20 |
| prix | `prix` | 2 |
| credit bail | `credit bail` | 2 |

### 4.2. Valores crudos completos (18)

| Valor crudo | Normalizado | Oportunidades |
| --- | --- | --- |
| Concesión directa - instrumental | `concesion directa instrumental` | 14.028 |
| Concurrencia competitiva - canónica | `concurrencia competitiva canonica` | 4.703 |
| Subvention | `subvention` | 1.537 |
| Concesión directa - canónica | `concesion directa canonica` | 792 |
| Prêt d'honneur | `pret d honneur` | 262 |
| 1 | `1` | 164 |
| Prêt | `pret` | 105 |
| Avance remboursable | `avance remboursable` | 91 |
| Allègement fiscal | `allegement fiscal` | 90 |
| 8 | `8` | 66 |
| Garantie | `garantie` | 51 |
| Appel à projet | `appel a projet` | 50 |
| Participation en capital | `participation en capital` | 34 |
| aide | `aide` | 33 |
| Exonération de charges sociales | `exoneration de charges sociales` | 20 |
| 2 | `2` | 18 |
| Prix | `prix` | 2 |
| Crédit-bail | `credit bail` | 2 |

> En BDNS el campo es la **forma de concesión**; en Francia es el **instrumento**. `1`/`2`/`8` son los 248 registros de EU, sin tipo: no los ofrezcas como opción.

## 5. Estado

No uses `status` crudo como opción: mezcla `abierta`/`open`, `cerrada`/`closed` y los códigos numéricos de EU. Mapea las opciones así:

| Etiqueta UI | Cláusula | Oportunidades |
| --- | --- | --- |
| Abierta con plazo | `status $in [abierta, open]` | 7.118 |
| Sin plazo | `status = sin_plazo` | 8.181 |
| Cerrada | `status $in [cerrada, closed]` | 6.327 |
| Próxima | `is_upcoming = true` | 174 |
| EU (sin estado) | `status $in [31094502, 31094501]` | 248 |

> **Abierta ≠ todo lo abierto.** `is_open = true` son 15.473 oportunidades: incluye las 8.181
> `sin_plazo` (sin fecha límite). Si el usuario espera "todo lo que se puede pedir hoy",
> filtra por `is_open = true`; si espera "con plazo de solicitud vigente", usa
> `status $in [abierta, open]`.
>
> La suma de las cinco opciones es el corpus completo (22.048), así que no se solapan.

### 5.1. Valores crudos completos de `status` (8)

| Valor crudo | Oportunidades | País |
| --- | --- | --- |
| sin_plazo | 8.181 | ES |
| cerrada | 6.315 | ES |
| abierta | 4.853 | ES |
| open | 2.265 | FR |
| 31094502 | 218 | EU |
| proxima | 174 | ES |
| 31094501 | 30 | EU |
| closed | 12 | FR |

### 5.2. Booleanos disponibles

| Campo | True | False | Sin dato |
| --- | --- | --- | --- |
| `is_open` | 15.473 | 6.327 | 248 |
| `is_upcoming` | 174 | 21.874 | 0 |
| `is_permanent` | 1.864 | 413 | 19.771 |

> `is_permanent` solo viene relleno para Francia (1.864 + 413 de 22.048). **No lo ofrezcas como filtro global**: para BDNS no significa nada.

## 6. Importe

Campo: `amount_value` (float, EUR) · `$gte` / `$lte`. No existe `currency`: está 100% a null en el parquet, así que no hay desplegable de moneda.

| Tramo | Oportunidades |
| --- | --- |
| < 10.000 € | 7.504 |
| 10.000 – 50.000 € | 6.306 |
| 50.000 – 200.000 € | 3.115 |
| 200.000 – 1.000.000 € | 1.679 |
| > 1.000.000 € | 874 |
| No especificado | 2.570 |

> 2.270 importes franceses son prosa (p. ej. "Subvention représentant 50 %...") y `parse_amount` los descarta a propósito: caen en "No especificado". Los 248 de EU tampoco tienen importe.

## 7. Plazo

Campo: `deadline_ordinal` (entero `date.toordinal()`) · `$gte` / `$lte`.

| Opción | Oportunidades |
| --- | --- |
| Sin plazo | 10.502 |
| Ya vencida | 6.005 |
| Vence en 8–30 días | 3.804 |
| Vence en > 90 días | 954 |
| Vence en 31–90 días | 417 |
| Vence en ≤ 7 días | 366 |

Con plazo: **11.546** · sin plazo: **10.502** (47% del corpus).

> Los tramos relativos se calcularon con fecha 2026-12-11 (fecha del índice). Si el desplegable es "vence en N días", genera los ordinales en tiempo de consulta con `date.today()`.
>
> **Aviso:** la búsqueda aplica `active_only=True` por defecto y descarta las vencidas, así que la opción "Ya vencida" (6.005) solo devuelve resultados con `--all` / `active_only=False`. No la pongas en el desplegable salvo que el usuario pida histórico.

## 8. Ubicación

Campo: `location_1..12` (regiones/provincias derivadas del texto) — **no** `geography_*`, que tiene 1.214 valores porque incluye municipios franceses.

Total: **94 valores**. Un tag puede repetirse por país.

> **Ruido de extracción:** algunos tags franceses aparecen en registros españoles porque
> se detectan en el texto (`ile de france` 10, `guadeloupe` 6, `reunion` 2). El caso
> `reunion` es un falso positivo: viene de la palabra española "reunión". Filtra siempre
> por `country` antes de cruzar ubicación, o corrige el alias en `locations.py`.

### España — 77 valores

| Valor normalizado | Oportunidades |
| --- | --- |
| canarias | 1.409 |
| andalucia | 1.310 |
| cataluna | 1.178 |
| comunidad valenciana | 1.135 |
| castilla la mancha | 1.086 |
| castilla y leon | 927 |
| extremadura | 747 |
| galicia | 585 |
| aragon | 437 |
| cordoba | 388 |
| murcia | 359 |
| ciudad real | 334 |
| valencia | 302 |
| baleares | 299 |
| toledo | 295 |
| madrid | 292 |
| asturias | 288 |
| cantabria | 273 |
| girona | 223 |
| lleida | 217 |
| alicante | 207 |
| cadiz | 203 |
| pais vasco | 200 |
| castellon | 190 |
| la rioja | 189 |
| navarra | 185 |
| a coruna | 175 |
| huesca | 161 |
| lugo | 159 |
| valladolid | 152 |
| salamanca | 151 |
| cuenca | 147 |
| jaen | 142 |
| almeria | 127 |
| badajoz | 125 |
| malaga | 124 |
| barcelona | 118 |
| caceres | 112 |
| leon | 110 |
| palencia | 109 |
| oviedo | 108 |
| guadalajara | 103 |
| sevilla | 100 |
| zamora | 98 |
| burgos | 94 |
| bilbao | 92 |
| tarragona | 86 |
| teruel | 80 |
| granada | 72 |
| zaragoza | 68 |
| huelva | 64 |
| cartagena | 58 |
| gijon | 53 |
| segovia | 53 |
| santander | 51 |
| soria | 48 |
| elche | 47 |
| san sebastian | 40 |
| albacete | 36 |
| logrono | 35 |
| vitoria | 35 |
| merida | 30 |
| pontevedra | 30 |
| pamplona | 28 |
| marbella | 24 |
| avila | 19 |
| benidorm | 15 |
| sagunto | 14 |
| ourense | 13 |
| gandia | 11 |
| denia | 10 |
| ile de france | 10 |
| jerez | 8 |
| torrevieja | 8 |
| guadeloupe | 6 |
| algeciras | 4 |
| reunion | 2 |

### Francia — 20 valores

| Valor normalizado | Oportunidades |
| --- | --- |
| grand est | 109 |
| nouvelle aquitaine | 80 |
| normandie | 77 |
| hauts de france | 76 |
| occitanie | 71 |
| provence alpes cote d azur | 69 |
| auvergne rhone alpes | 65 |
| bourgogne franche comte | 61 |
| bretagne | 58 |
| ile de france | 56 |
| reunion | 54 |
| guadeloupe | 47 |
| pays de la loire | 36 |
| centre val de loire | 33 |
| martinique | 25 |
| nouvelle caledonie | 25 |
| guyane | 21 |
| mayotte | 14 |
| corse | 11 |
| polynesie francaise | 11 |

### Unión Europea — 2 valores

| Valor normalizado | Oportunidades |
| --- | --- |
| comunidad valenciana | 1 |
| valencia | 1 |

## Notas de implementación

- **Multi-selección escalar** (`country`, `opportunity_type_norm`, `status`): `{"campo": {"$in": [v1, v2]}}`.
- **Sector/beneficiario exactos**: no admiten `$in` porque son claves numeradas; usa `{"$or": [{"sector_1": v}, {"sector_2": v}, …]}` sobre los 30 slots.
- **Etiquetas canónicas de sector/beneficiario**: hoy solo funcionan como post-filtro `contains_any`, limitado a `RAG_FILTER_CANDIDATE_MAX = 200` candidatos. Si el desplegable es navegación y no búsqueda semántica, añade `sector_bucket_*` / `beneficiary_bucket_*` en `dataset.metadata()` al ingestar.
- **Idioma**: no lo ofrezcas. `language` está corrupto en BDNS (guarda el título en la lengua cooficial; 14.674 registros vacíos y 4.712 valores únicos). Solo `fr` y `en` son códigos reales y coinciden con `source`.
- **Organismo**: 2.601 valores normalizados. Si lo expones, que sea un combobox con búsqueda, no un desplegable cerrado.
- **Filtros que ya existen en la CLI**: `--source --country --status --type --sector --beneficiary --location --amount-min --amount-max --deadline-after --deadline-before --all`.

---

Generado a partir de `data/rag_index` y del parquet del dataset `Funding-finder/Funding_Finder_Dataset` (snapshot `22b8dcbb`).
