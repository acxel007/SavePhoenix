# SavePhoenix · Plan de sitio / Website plan

**Borrador interno · No publicar / Internal draft · Do not publish**

## Español

Abrí [index.html](index.html) o [en.html](en.html) con los tres recursos locales al lado. No requiere compilación, servidor ni cuenta. El fénix reproduce el dibujo propio de [arcade.py](https://github.com/acxel007/SavePhoenix/blob/fcebac7ba3180695701e6c776d443a9a68625790/arcade.py) sobre un paisaje SVG nuevo. El selector usa enlaces y no recuerda preferencias. Las FAQ usan controles HTML nativos. El prototipo no tiene scripts, formularios, telemetría, cookies ni recursos remotos. El bloqueo de indexación no protege el acceso. Mantené la vista previa privada.

### Arquitectura propuesta

| Ruta futura | Contenido y condición |
|---|---|
| `/`, `/en/` | Inicio, funciones, límites, estado y enlaces visibles a soporte y privacidad. |
| `/ayuda/`, `/en/help/` | Guías y FAQ con versiones y pruebas físicas documentadas. |
| `/soporte/`, `/en/support/` | Canal dedicado y verificado, responsable y pautas para quitar información privada. |
| `/privacidad/`, `/en/privacy/` | Política pública aprobada para el sitio y la aplicación en el mismo dominio que el inicio. |
| `/terminos/`, `/en/terms/` | Condiciones revisadas y versionadas. |

**Decisión propuesta.** Cloudflare Pages Free para archivos estáticos, con hospedaje estimado de USD 0 bajo los términos y límites vigentes (500 compilaciones mensuales al consultar [1]). Revisar cambios antes de activar. Dominio y correo aparte. Confirmar con Acxel coste de alta, renovación, impuestos y soporte. No se compró ni configuró nada. Publicar en el futuro solo una carpeta aprobada de recursos web, excluyendo repositorio, este plan, binarios y datos de prueba. Sin API ni backend en esta fase.

### Antes de autorizar una publicación

- [ ] Acordar con Acxel la identidad del responsable, jurisdicción, titular y custodios del dominio, recuperación, renovación y presupuesto. Preparar un canal de soporte dedicado y probar recepción y respuesta.
- [ ] Validar el portable con datos ficticios en Windows físico, USB y Legion Go. Documentar resultados y resolver incidentes de pérdida o privacidad. Mantener el acceso privado hasta una decisión explícita.
- [ ] Revisar con asesoría legal los datos del sitio, registros del proveedor, métricas de sesión, informes voluntarios, soporte, conservación, eliminación, derechos y condiciones. Aprobar y fechar ambos idiomas. Retirar avisos de borrador solo tras aprobación.
- [ ] Tras autorización, asociar el dominio en Pages [2], configurar DNS, HTTPS y redirecciones, verificar titularidad en Search Console por TXT y vincular al proyecto de Google al propietario autorizado. Revisar marca, dominio, inicio y política en el consentimiento OAuth [3].
- [ ] Mantener Drive fuera de la oferta pública. Obtener consentimiento expreso previo por escrito de Google para respaldar contenido en Drive [4]. La verificación de marca por sí sola no concede ese permiso. No publicar clientes ni credenciales.
- [ ] Si se opta por MSIX, preparar URL de privacidad y soporte comprobable [5]. Proponer audiencia privada desde el primer envío y revisar restricciones antes de pasar a pública [6]. El portable actual no es una publicación en Store.
- [ ] Verificar enlaces, teclado, contraste, móvil, accesibilidad, ausencia de rastreo, caché, redirecciones y reversión. Tras una eventual publicación, repetir las comprobaciones desde fuera y revisar renovaciones, soporte y cambios de políticas.

## English

Open [en.html](en.html) or [index.html](index.html) alongside the three local assets. No build, server or account is required. The app’s own [phoenix sprite](https://github.com/acxel007/SavePhoenix/blob/fcebac7ba3180695701e6c776d443a9a68625790/arcade.py) appears over an original SVG landscape. Language links store no preference. FAQs use native HTML controls. No scripts, forms, analytics, cookies or remote assets. Indexing directives are not access controls. Keep the preview private.

### Proposed architecture

Use the route pairs above for bilingual home pages with capabilities and test status, versioned help and FAQs, dedicated support with redaction instructions, approved privacy notices for the app and site on the home page domain, and versioned terms. These routes are proposals only.

**Decision.** Prefer Cloudflare Pages Free for static hosting at an estimated USD 0 subject to current terms and limits (500 builds per month when checked [1]). Recheck before activation. Confirm actual domain registration, renewal, taxes, email and support costs with Acxel. Nothing has been purchased or configured. Only a reviewed static asset directory should eventually go live. Exclude this plan, repository files, binaries and test data. No API or backend planned for this phase.

### Publication gates

- [ ] Agree with Acxel on operator identity, jurisdiction, domain ownership, administrators, recovery, renewal and budget. Set up a dedicated support channel and test replies.
- [ ] Validate with dummy saves on physical Windows PCs, USB and Legion Go. Record results and resolve data loss or privacy issues. Stay private until explicitly approved.
- [ ] Obtain legal review of hosting logs, app and site data, session metrics, optional reports, support, retention, deletion, rights and terms. Approve and date both languages before removing draft labels.
- [ ] Once authorized, associate the custom domain in Pages [2], configure DNS, HTTPS and redirects, verify ownership via DNS TXT in Search Console and associate the verified owner with the Google project. Align OAuth branding, verified domain, home page and privacy links [3].
- [ ] Keep Drive out of public availability. Obtain Google’s express prior written consent for the backup use case [4] separately from brand verification. Keep OAuth configuration and credentials out of the site.
- [ ] For a possible MSIX listing, prepare a privacy URL and tested support details [5]. Plan a private audience from the first submission and review restrictions before switching to public [6]. The portable build is separate from Store distribution.
- [ ] Check links, keyboard access, contrast, mobile layout, accessibility, tracking, cache, redirects and rollback. After any approved launch, repeat externally and monitor renewals, support and policy changes.

## Fuentes oficiales / Official sources

1. [Cloudflare Pages · Limits](https://developers.cloudflare.com/pages/platform/limits/)

2. [Cloudflare Pages · Custom domains](https://developers.cloudflare.com/pages/configuration/custom-domains/)

3. [Google OAuth · Brand verification](https://developers.google.com/identity/protocols/oauth2/production-readiness/brand-verification)

4. [Google Drive API · Terms of Service](https://developers.google.com/workspace/drive/api/terms)

5. [Microsoft Store · MSIX support info](https://learn.microsoft.com/en-us/windows/apps/publish/publish-your-app/msix/support-info)

6. [Microsoft Store · MSIX visibility options](https://learn.microsoft.com/en-us/windows/apps/publish/publish-your-app/msix/visibility-options)
