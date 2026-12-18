package main

import (
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"unsafe"
)

func showError(message string) {
	user := syscall.NewLazyDLL("user32.dll")
	box := user.NewProc("MessageBoxW")
	title, _ := syscall.UTF16PtrFromString("SavePhoenix")
	info, _ := syscall.UTF16PtrFromString(message)
	box.Call(0, uintptr(unsafe.Pointer(info)), uintptr(unsafe.Pointer(title)), 0x10)
}

func main() {
	launcher, err := os.Executable()
	if err != nil {
		showError("No se pudo localizar SavePhoenix. / Could not locate SavePhoenix.")
		os.Exit(1)
	}
	home := filepath.Dir(launcher)
	runtime := filepath.Join(home, "runtime", "pythonw.exe")
	boot := filepath.Join(home, "app", "boot_savephoenix.py")
	for _, path := range []string{runtime, boot} {
		if info, err := os.Stat(path); err != nil || !info.Mode().IsRegular() {
			showError("Extraé todo el ZIP antes de abrir SavePhoenix. / Extract the entire ZIP before opening SavePhoenix. / Extraia todo o ZIP antes de abrir o SavePhoenix.")
			os.Exit(1)
		}
	}
	args := []string{"-I", "-B", boot}
	if len(os.Args) == 2 && (os.Args[1] == "--self-test" || os.Args[1] == "--minimized") {
		args = append(args, os.Args[1])
	}
	command := exec.Command(runtime, args...)
	command.Dir = filepath.Join(home, "app")
	env := make([]string, 0, len(os.Environ())+1)
	for _, pair := range os.Environ() {
		if !strings.HasPrefix(strings.ToUpper(pair), "SAVEPHOENIX_PORTABLE_HOME=") {
			env = append(env, pair)
		}
	}
	command.Env = append(env, "SAVEPHOENIX_PORTABLE_HOME="+home)
	if err := command.Start(); err != nil {
		showError("No se pudo iniciar SavePhoenix. / SavePhoenix could not start. / Não foi possível iniciar o SavePhoenix.")
		os.Exit(1)
	}
	// The GUI child owns its lifecycle; do not keep a second process resident.
	if len(os.Args) == 2 && os.Args[1] == "--self-test" {
		if err := command.Wait(); err != nil {
			os.Exit(1)
		}
	} else {
		_ = command.Process.Release()
	}
}
