# SavePhoenix · Conservacion 02 · Auditoría del lanzador / Launcher audit

**ES** · El portable entregado conserva Go 1.26.0. Solo se recompiló el lanzador sin cambios en Linux x86-64 con Go 1.26.12. Comprueba los archivos locales e inicia Python con `-I -B`. Dos compilaciones con la misma caché produjeron bytes idénticos. El candidato no está disponible en Library ni se distribuye aquí.

**EN** · The delivered portable retains Go 1.26.0. Only the unchanged launcher was rebuilt on Linux x86-64 with Go 1.26.12. It checks local files and starts Python with `-I -B`. Two builds sharing the same cache produced identical bytes. The candidate is unavailable in Library and is not distributed here.

## Procedencia / Provenance

[Go 1.26.12](https://go.dev/doc/devel/release#go1.26.12) · [Índice oficial / Official index](https://go.dev/dl/?mode=json&include=all) · [Descarga / Download](https://go.dev/dl/go1.26.12.linux-amd64.tar.gz)

| Archivo / File | SHA-256 |
|---|---|
| `go1.26.12.linux-amd64.tar.gz` | `625e6b3f7170876645a980a9c5813c1bba8b3182ba2d06f002b8dcbb599b9f1f` |
| `build_windows/main_windows.go` | `c7b308f5668423f0c55f075eaebf996ce303570a1bb42b67ce9b6010d9b5dd01` |
| `SavePhoenix.exe` · 1 843 712 bytes | `2ad199f009b601dd897166471be564c209202273d5ac6e57f6f577de7d46dca0` |

**ES** · Se contrastó el SHA-256 del compilador con el índice oficial antes de extraerlo. Ejecutar desde la raíz del repositorio en Bash.
**EN** · The toolchain SHA-256 was checked against the official index before extraction. Run in Bash from the repository root.

```bash
set -eu
rev=7bd261c67515122964cef598eb9d6649adf8662e
work=$(mktemp -d)
git show "$rev:build_windows/main_windows.go" > "$work/main_windows.go"
cd "$work"
echo 'c7b308f5668423f0c55f075eaebf996ce303570a1bb42b67ce9b6010d9b5dd01  main_windows.go' | sha256sum -c -
curl -fsSLO --proto '=https' https://go.dev/dl/go1.26.12.linux-amd64.tar.gz
echo '625e6b3f7170876645a980a9c5813c1bba8b3182ba2d06f002b8dcbb599b9f1f  go1.26.12.linux-amd64.tar.gz' | sha256sum -c -
tar -xzf go1.26.12.linux-amd64.tar.gz
export GOOS=windows GOARCH=amd64 CGO_ENABLED=0 GOTOOLCHAIN=local GOPROXY=off GOCACHE="$PWD/go-cache"
./go/bin/go version
for out in SavePhoenix.exe repeat.exe
do
  ./go/bin/go build -trimpath -ldflags '-s -w -H windowsgui' -o "$out" main_windows.go
done
cmp SavePhoenix.exe repeat.exe
./go/bin/go version -m SavePhoenix.exe
file SavePhoenix.exe
sha256sum SavePhoenix.exe
```

**Resultado / Result** · `go version go1.26.12 linux/amd64` · `GOOS=windows` · `GOARCH=amd64` · `CGO_ENABLED=0` · PE32+ GUI x86-64.

## Alcance y pendientes / Scope and pending checks

**ES** · Dot cotejó byte a byte los avisos de licencia de 21 distribuciones. urllib3 2.8.1 ya incorpora la corrección de [GHSA-8qhf-47q9-4g2j](https://github.com/advisories/GHSA-8qhf-47q9-4g2j). La revisión no cubre todas las CVE. Falta probar el candidato en una copia aislada del portable en Windows físico. Ejecutar `.\\SavePhoenix.exe --self-test`, verificar el resultado y comprobar el arranque, respaldo y restauración con datos ficticios. No hay certificación.

**EN** · Dot compared license notices for 21 distributions byte for byte. urllib3 2.8.1 includes the fix for GHSA-8qhf-47q9-4g2j. This review does not cover all CVEs. Physical Windows testing remains pending. Use an isolated copy of the portable package, run `.\\SavePhoenix.exe --self-test`, verify the result and check launch, backup and restore with dummy data. No certification is implied.
