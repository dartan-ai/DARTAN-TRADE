// Enlace une DARTAN TRADE a la red privada de Tailscale de la persona sin instalar nada en Windows.
//
// Usa tsnet, la biblioteca oficial de Tailscale, así que no pide permisos de administrador. Solo pasa
// un puerto hacia la web de este PC y solo a los dispositivos de esa red privada. No publica en Internet.
package main

import (
	"context"
	"flag"
	"io"
	"log"
	"net"
	"os"
	"path/filepath"
	"time"

	"tailscale.com/envknob"
	"tailscale.com/ipn"
	"tailscale.com/tsnet"
)

func main() {
	dir := flag.String("dir", ".", "carpeta donde se guardan la identidad del PC y el enlace de inicio de sesión")
	address := flag.String("direccion", "remoto.txt", "archivo donde se escribe la dirección del PC en la red privada")
	name := flag.String("nombre", "dartan-trade", "nombre del PC en la red privada")
	port := flag.String("puerto", "55055", "puerto en la red privada")
	target := flag.String("destino", "127.0.0.1:55055", "dirección local de la web")
	control := flag.String("control", "", "servidor de coordinación, solo para pruebas")
	flag.Parse()

	envknob.SetNoLogsNoSupport() // los registros se quedan en este PC
	s := &tsnet.Server{Dir: filepath.Join(*dir, "estado"), Hostname: *name, ControlURL: *control, UserLogf: log.Printf}
	defer s.Close()
	ln, err := s.Listen("tcp", ":"+*port)
	if err != nil {
		log.Fatal(err)
	}
	go watch(s, filepath.Join(*dir, "entrar.txt"), *address, *port)
	for {
		c, err := ln.Accept()
		if err != nil {
			log.Fatal(err)
		}
		go forward(c, *target)
	}
}

// watch deja en un archivo el enlace para iniciar sesión mientras haga falta y, después, la dirección del PC.
func watch(s *tsnet.Server, login, address, port string) {
	for ; ; time.Sleep(2 * time.Second) {
		lc, err := s.LocalClient()
		if err != nil {
			continue
		}
		st, err := lc.StatusWithoutPeers(context.Background())
		if err != nil {
			continue
		}
		if st.BackendState != ipn.Running.String() {
			save(login, st.AuthURL)
			continue
		}
		save(login, "")
		if ip4, _ := s.TailscaleIPs(); ip4.IsValid() {
			save(address, "http://"+net.JoinHostPort(ip4.String(), port))
		}
	}
}

// save escribe el texto solo si ha cambiado. Vacío borra el archivo.
func save(path, text string) {
	old, err := os.ReadFile(path)
	if string(old) == text && (err == nil || text == "") {
		return
	}
	if text == "" {
		err = os.Remove(path)
	} else {
		err = os.WriteFile(path, []byte(text), 0o600)
	}
	if err != nil {
		log.Print(err)
	}
}

func forward(c net.Conn, target string) {
	defer c.Close()
	web, err := net.DialTimeout("tcp", target, 5*time.Second)
	if err != nil {
		return
	}
	defer web.Close()
	done := make(chan struct{}, 2)
	pipe := func(to, from net.Conn) {
		io.Copy(to, from)
		if w, ok := to.(interface{ CloseWrite() error }); ok {
			w.CloseWrite()
		}
		done <- struct{}{}
	}
	go pipe(web, c)
	go pipe(c, web)
	<-done
	<-done
}
