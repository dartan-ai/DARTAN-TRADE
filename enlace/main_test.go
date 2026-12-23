package main

import (
	"io"
	"net"
	"os"
	"path/filepath"
	"testing"
)

func TestForwardPassesBothWays(t *testing.T) {
	web, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer web.Close()
	go func() {
		c, _ := web.Accept()
		defer c.Close()
		b, _ := io.ReadAll(c) // espera a que el cliente termine de enviar
		c.Write(append([]byte("eco "), b...))
	}()
	in, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer in.Close()
	go func() {
		c, _ := in.Accept()
		forward(c, web.Addr().String())
	}()
	c, err := net.Dial("tcp", in.Addr().String())
	if err != nil {
		t.Fatal(err)
	}
	defer c.Close()
	c.Write([]byte("hola"))
	c.(*net.TCPConn).CloseWrite()
	if got, _ := io.ReadAll(c); string(got) != "eco hola" {
		t.Fatalf("llega %q", got)
	}
}

func TestSaveWritesAndRemoves(t *testing.T) {
	p := filepath.Join(t.TempDir(), "x.txt")
	save(p, "")
	save(p, "uno")
	if b, _ := os.ReadFile(p); string(b) != "uno" {
		t.Fatalf("guarda %q", b)
	}
	save(p, "")
	if _, err := os.Stat(p); !os.IsNotExist(err) {
		t.Fatal("no borra el archivo")
	}
}
