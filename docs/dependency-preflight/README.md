# Preparacion 02 · Dependencias / Dependency review

2026-12-22 UTC · Windows x64 · [3e65710d8a8e7e99c086aa63c80af02df90f693c](https://github.com/acxel007/SavePhoenix/tree/3e65710d8a8e7e99c086aa63c80af02df90f693c) · [lock](../../build_windows/wheels-win-amd64.json) SHA-256 `3f29c669b1a5514004ec29a28c558e9fe279f2f5f2009686926afa7fe0985543`

**ES** · Inventario según la receta de la entrega y la identificación previa de su lanzador. No se volvió a inspeccionar el ZIP. Sin P1 confirmado. **P2 de mantenimiento** para el lanzador antes de ampliar el piloto. Mantener la beta entregada para la prueba física. El alcance de las correcciones en las funciones de Windows utilizadas sigue pendiente.

**EN** · Inventory based on the delivery recipe and prior launcher identification. The ZIP was not reinspected. No confirmed P1. **P2 maintenance** for the launcher before expanding the pilot. Keep the delivered beta for field testing. Applicability to the Windows functions used remains unverified.

## Windows

- **Go 1.26.0** (2026-02-10) · [Lanzador entregado / shipped launcher source](../../build_windows/main_windows.go). [Go releases](https://go.dev/doc/devel/release#go1.26.0) · `os` security fixes in 1.26.1 (03-05), 1.26.2 (04-07), 1.26.5 (07-07), 1.26.9 (10-08) and `syscall` in 1.26.3 (05-07), all 2026. [1.26.12](https://go.dev/doc/devel/release#go1.26.12) (2026-12-08) · `mime`, `mime/multipart`, `net/http`.
- **Go 1.26.12** · [Candidato sin distribuir / unshipped candidate](https://github.com/acxel007/SavePhoenix/blob/42a0229f10129c88528c9ea7a25bac0593b6a051/docs/BUILD-AUDIT.md) · EXE SHA-256 `2ad199f009b601dd897166471be564c209202273d5ac6e57f6f577de7d46dca0`. Fuente idéntica / matching source SHA-256 `c7b308f5668423f0c55f075eaebf996ce303570a1bb42b67ce9b6010d9b5dd01`.
- **CPython 3.13.18** · [build 20261215](../../build_windows/README.md) · [archive SHA-256](../../build_windows/portable_build.py) `8eeb270d51cc9cd544cb6c314719f170b251859b61016ec7915494d016ef5932`. [python.org](https://www.python.org/downloads/release/python-31318/) · HTTP 403 (proxy).

**ES** · El lanzador usa `os.Executable`, `os.Stat`, `os/exec` y `syscall` para tareas locales. Importar un paquete corregido no demuestra que la función afectada sea alcanzable. Tras la prueba física, revisar avisos vigentes por plataforma y función, probar el candidato aislado con `--self-test`, arranque normal y minimizado, respaldo y restauración ficticios antes de cualquier sustitución. Queda por comprobar el contenido exacto del runtime y sus bibliotecas nativas.

**EN** · The launcher uses those OS calls for local tasks. Importing a patched package does not establish reachability. After field testing, check current advisories by platform and function. Test the isolated candidate with `--self-test`, normal and minimized startup, dummy backup and restore before any replacement. The exact runtime contents and bundled native libraries still require verification.

## PyPI · 21/21

**ES** · Cada enlace identifica la versión consultada. ✓ indica coincidencia del nombre de archivo y SHA-256, sin retirada de ese archivo. 0 significa lista `vulnerabilities` vacía para esa versión en PyPI. Fecha de subida del wheel en UTC. No se descargaron paquetes ni se verificó el contenido instalado.

**EN** · Each link identifies the exact version queried. ✓ means matching filename and SHA-256, file not yanked. 0 means PyPI returned an empty version-specific advisory list. Dates are UTC wheel uploads. No packages were downloaded or installed contents verified.

| Wheel | Versión / Version | UTC | SHA-256 | Avisos / Advisories |
|---|---|---|---|---|
| [certifi](https://pypi.org/pypi/certifi/2026.11.20/json) | 2026.11.20 | 2026-11-20 | ✓ | 0 |
| [cffi](https://pypi.org/pypi/cffi/2.1.1/json) | 2.1.1 | 2026-08-03 | ✓ | 0 |
| [charset_normalizer](https://pypi.org/pypi/charset-normalizer/3.5.3/json) | 3.5.3 | 2026-11-23 | ✓ | 0 |
| [cryptography](https://pypi.org/pypi/cryptography/51.0.1/json) | 51.0.1 | 2026-12-04 | ✓ | 0 |
| [google_auth](https://pypi.org/pypi/google-auth/2.63.7/json) | 2.63.7 | 2026-12-15 | ✓ | 0 |
| [google_auth_oauthlib](https://pypi.org/pypi/google-auth-oauthlib/1.6.0/json) | 1.6.0 | 2026-12-15 | ✓ | 0 |
| [idna](https://pypi.org/pypi/idna/3.22/json) | 3.22 | 2026-12-10 | ✓ | 0 |
| [jaraco.classes](https://pypi.org/pypi/jaraco-classes/3.4.0/json) | 3.4.0 | 2024-03-31 | ✓ | 0 |
| [jaraco_context](https://pypi.org/pypi/jaraco-context/6.1.2/json) | 6.1.2 | 2026-03-20 | ✓ | 0 |
| [jaraco_functools](https://pypi.org/pypi/jaraco-functools/4.6.0/json) | 4.6.0 | 2026-07-14 | ✓ | 0 |
| [keyring](https://pypi.org/pypi/keyring/25.7.0/json) | 25.7.0 | 2025-11-16 | ✓ | 0 |
| [more_itertools](https://pypi.org/pypi/more-itertools/11.2.1/json) | 11.2.1 | 2026-10-14 | ✓ | 0 |
| [oauthlib](https://pypi.org/pypi/oauthlib/4.0.1/json) | 4.0.1 | 2026-10-31 | ✓ | 0 |
| [pyasn1](https://pypi.org/pypi/pyasn1/0.6.5/json) | 0.6.5 | 2026-10-27 | ✓ | 0 |
| [pyasn1_modules](https://pypi.org/pypi/pyasn1-modules/0.4.2/json) | 0.4.2 | 2025-03-28 | ✓ | 0 |
| [pycparser](https://pypi.org/pypi/pycparser/3.12/json) | 3.12 | 2026-10-22 | ✓ | 0 |
| [pywin32_ctypes](https://pypi.org/pypi/pywin32-ctypes/0.2.3/json) | 0.2.3 | 2024-08-14 | ✓ | 0 |
| [requests](https://pypi.org/pypi/requests/2.34.2/json) | 2.34.2 | 2026-05-14 | ✓ | 0 |
| [requests_oauthlib](https://pypi.org/pypi/requests-oauthlib/2.0.0/json) | 2.0.0 | 2024-03-22 | ✓ | 0 |
| [tzdata](https://pypi.org/pypi/tzdata/2026.6/json) | 2026.6 | 2026-10-28 | ✓ | 0 |
| [urllib3](https://pypi.org/pypi/urllib3/2.8.1/json) | 2.8.1 | 2026-12-15 | ✓ | 0 |

## Verificación de Dot en navegador público / Dot’s public browser checks

**ES** · Dot verificó en [python.org](https://www.python.org/downloads/release/python-31318/) que CPython 3.13.18 se publicó el 25 de octubre de 2026. La rama 3.13 recibe solo correcciones de seguridad hasta octubre de 2028. La publicación incluye CVE-2026-115557 (CA eMudhra), CVE-2026-77214 y CVE-2026-102633 (Expat 2.9.0) y CVE-2024-3220 (mimetypes en Windows). Estas notas describen la versión de origen. El proxy local devolvió 403.

**EN** · Dot verified the upstream CPython 3.13.18 release of 25 October 2026. The 3.13 branch receives security fixes only through October 2028. The fixes listed above apply to the upstream release. They do not establish the contents of the Windows build. The local proxy returned 403.

**ES** · Dot comprobó el [aviso de urllib3](https://github.com/urllib3/urllib3/security/advisories/GHSA-8qhf-47q9-4g2j) del 15 de diciembre de 2026. Afecta a versiones desde 2.6.0 hasta antes de 2.8.1. La versión fijada, [2.8.1](https://github.com/urllib3/urllib3/releases/tag/2.8.1), corrige el problema y también incluye parches para CVE-2026-141412, CVE-2026-141414 y CVE-2026-141415.

**EN** · Dot verified urllib3’s advisory dated 15 December 2026. It affects versions ≥2.6.0 and <2.8.1. The pinned release 2.8.1 fixes the issue and includes the three additional CVE patches listed above.

**ES** · La URL general de GitHub devolvió 404 en la consulta inicial. OSV sigue pendiente para el lote y el aviso individual (403 del proxy). Un cero en PyPI no descarta vulnerabilidades.

**EN** · The generic GitHub URL initially returned 404. Both OSV checks remain pending (proxy 403). A zero on PyPI cannot rule out vulnerabilities.

## Repetición desde la raíz / Repeat from repository root

Solo metadatos públicos. Revisar fechas, versiones afectadas y retiradas de cada aviso antes de decidir. / Public metadata only. Check dates, affected versions and withdrawals for each reported advisory before deciding.

```python
import json, re, urllib.request as web
from pathlib import Path

queries = []
for row in json.loads(Path("build_windows/wheels-win-amd64.json").read_text()):
    name, version = row["name"].split("-")[:2]
    name = re.sub("[_.]+", "-", name)
    queries.append(dict(package=dict(ecosystem="PyPI", name=name), version=version))
    data = json.load(web.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=15))
    wheel = next(w for w in data["urls"] if w["filename"] == row["name"])
    print(name, version, wheel["upload_time"], wheel["digests"]["sha256"] == row["sha256"],
          wheel["yanked"], data["vulnerabilities"])
request = web.Request("https://api.osv.dev/v1/querybatch", json.dumps({"queries":queries}).encode(),
                      {"Content-Type":"application/json"})
for query, result in zip(queries, json.load(web.urlopen(request, timeout=30))["results"], strict=True):
    print(query, result)
```

```sh
curl -fsSL https://www.python.org/downloads/release/python-31318/
curl -fsSL https://api.osv.dev/v1/vulns/GHSA-8qhf-47q9-4g2j
curl -fsSL https://github.com/urllib3/urllib3/security/advisories/GHSA-8qhf-47q9-4g2j
curl -fsSL https://github.com/urllib3/urllib3/releases/tag/2.8.1
```
