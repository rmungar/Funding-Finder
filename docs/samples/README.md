# Documentos de prueba

Perfiles sintéticos de empresa para probar la carga de documentos de la aplicación
(pestaña de chat: PDF o TXT de hasta 5 MB). Siguen la misma estructura que
`samples/profil-boulangerie.pdf`: empresa, actividad, proyecto, necesidad de
financiación, cifras y búsqueda sugerida.

| Archivo | Empresa | País / región | Sector | Fase / tipo | Financiación |
|---|---|---|---|---|---|
| `perfil-hotel-rural-canarias.pdf` | Hotel Rural Los Volcanes S.L. | España / Canarias | Turismo y hostelería | Pyme consolidada | 120 000 EUR |
| `perfil-cooperativa-agroecologica-cordoba.pdf` | Cooperativa Agroecológica Tierra Viva | España / Andalucía | Agroalimentario | Cooperativa | 90 000 EUR |
| `perfil-startup-ia-valencia.pdf` | SubvenIA S.L. | España / Comunidad Valenciana | IA y software | Startup seed | 250 000 EUR |
| `profil-hotel-rural-pyrenees.pdf` | SARL Les Cimes d'Aure | Francia / Occitania | Turismo y hostelería | Pyme consolidada | 180 000 EUR |
| `profil-association-culturelle-marseille.pdf` | Association La Fabrique Sonore | Francia / PACA | Cultura y educación | Asociación | 75 000 EUR |
| `perfil-pyme-economia-circular-bilbao.pdf` | ReutilizaBiz S.L. | España / País Vasco | Economía circular | Pyme | 320 000 EUR |

Todos los documentos son de una sola página, tienen texto extraíble (no son
escaneos) y se han validado con `profile.read_document`, la misma función que usa
la aplicación para leerlos.

Para regenerarlos:

```bash
python scripts/generate_sample_profiles.py --out docs/samples
```

Los PDFs de referencia originales están en `samples/` (`profil-boulangerie.pdf`
y `scan-sans-texte.pdf`; este último es un escaneo sin texto para comprobar el
error de archivo vacío).
