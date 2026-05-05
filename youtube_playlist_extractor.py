#!/usr/bin/env python3
"""
YouTube Playlist URL Extractor
Usa yt-dlp para extraer TODOS los videos sin límite ni cortes.
Instala yt-dlp automáticamente si no está disponible.
"""

import sys
import re
import subprocess
import json
import os
from datetime import datetime


def instalar_ytdlp():
    """Instala yt-dlp si no está disponible."""
    print("📦 Instalando yt-dlp...")
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "yt-dlp", "--quiet"],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        print(f"❌ Error instalando yt-dlp: {result.stderr}")
        sys.exit(1)
    print("✅ yt-dlp instalado correctamente.\n")


def verificar_ytdlp():
    """Verifica si yt-dlp está instalado, si no lo instala."""
    try:
        import yt_dlp
        return yt_dlp
    except ImportError:
        instalar_ytdlp()
        try:
            import yt_dlp
            return yt_dlp
        except ImportError:
            print("❌ No se pudo importar yt-dlp después de instalarlo.")
            sys.exit(1)


def extraer_playlist_id(url: str):
    match = re.search(r"[?&]list=([a-zA-Z0-9_-]+)", url)
    return match.group(1) if match else None


def obtener_todos_los_videos(playlist_url: str) -> tuple:
    """
    Usa yt-dlp para extraer TODOS los videos de la playlist.
    Retorna (videos, titulo_playlist)
    """
    yt_dlp = verificar_ytdlp()

    videos = []
    titulo_playlist = "Playlist"

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,       # Solo metadatos, no descarga nada
        "ignoreerrors": True,       # Salta videos con error sin detenerse
        "playlistend": None,        # Sin límite
    }

    print("📡 Extrayendo playlist con yt-dlp...")

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(playlist_url, download=False)

    if not info:
        raise ValueError("No se pudo obtener información de la playlist.")

    titulo_playlist = info.get("title", "Playlist")
    entries = info.get("entries", [])

    for i, entry in enumerate(entries, start=1):
        if not entry:
            # Video que yt-dlp no pudo obtener (privado/eliminado)
            videos.append({
                "indice": str(i),
                "titulo": "[No disponible]",
                "video_id": "",
                "url": "",
                "duracion": "N/A",
                "disponible": False,
            })
            continue

        video_id = entry.get("id", "")
        titulo = entry.get("title", "Sin título")
        duracion_seg = entry.get("duration")
        url_video = entry.get("url") or (f"https://www.youtube.com/watch?v={video_id}" if video_id else "")

        # Formatear duración de segundos a MM:SS o HH:MM:SS
        duracion_str = "N/A"
        if duracion_seg:
            try:
                seg = int(duracion_seg)
                h, r = divmod(seg, 3600)
                m, s = divmod(r, 60)
                duracion_str = f"{h}:{m:02}:{s:02}" if h else f"{m}:{s:02}"
            except Exception:
                pass

        disponible = titulo not in ("[Deleted video]", "[Private video]", "")

        videos.append({
            "indice": str(i),
            "titulo": titulo,
            "video_id": video_id,
            "url": url_video,
            "duracion": duracion_str,
            "disponible": disponible,
        })

    return videos, titulo_playlist


def guardar_en_txt(videos: list, playlist_id: str, titulo_playlist: str) -> str:
    titulo_limpio = re.sub(r'[\\/*?:"<>|]', "", titulo_playlist).strip()[:50]
    nombre_archivo = f"playlist_{titulo_limpio}.txt"
    fecha = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    disponibles  = [v for v in videos if v["disponible"] and v["url"]]
    no_disponibles = [v for v in videos if not v["disponible"] or not v["url"]]

    with open(nombre_archivo, "w", encoding="utf-8") as f:
        f.write("=" * 60 + "\n")
        f.write(f"  PLAYLIST : {titulo_playlist}\n")
        f.write(f"  ID       : {playlist_id}\n")
        f.write(f"  Extraído : {fecha}\n")
        f.write("=" * 60 + "\n")
        f.write(f"  Total de videos      : {len(videos)}\n")
        f.write(f"  Videos disponibles   : {len(disponibles)}\n")
        if no_disponibles:
            f.write(f"  No disponibles       : {len(no_disponibles)}\n")
        f.write("=" * 60 + "\n\n")

        # URLs limpias
        f.write("--- URLS ---\n\n")
        for v in disponibles:
            f.write(v["url"] + "\n")

        # Videos no disponibles
        if no_disponibles:
            f.write("\n\n--- NO DISPONIBLES (privados/eliminados) ---\n\n")
            for v in no_disponibles:
                f.write(f"[{v['indice']}] {v['titulo']}\n")

        # Detalle completo
        f.write("\n\n--- DETALLE COMPLETO ---\n\n")
        for v in videos:
            estado = "✓" if v["disponible"] else "✗ NO DISPONIBLE"
            f.write(f"[{v['indice']}] {v['titulo']}  {estado}\n")
            if v["url"]:
                f.write(f"    URL      : {v['url']}\n")
            f.write(f"    Duración : {v['duracion']}\n\n")

    return nombre_archivo


def main():
    print("=" * 60)
    print("   YouTube Playlist URL Extractor  (yt-dlp, sin límite)")
    print("=" * 60)

    if len(sys.argv) > 1:
        playlist_url = sys.argv[1]
    else:
        playlist_url = input("\n🔗 Pega la URL de la playlist de YouTube:\n> ").strip()

    if not playlist_url:
        print("❌ No se ingresó ninguna URL.")
        sys.exit(1)

    playlist_id = extraer_playlist_id(playlist_url)
    if not playlist_id:
        print("❌ No se encontró el ID de la playlist en la URL.")
        sys.exit(1)

    print(f"✅ ID detectado: {playlist_id}")

    try:
        videos, titulo = obtener_todos_los_videos(playlist_url)
    except Exception as e:
        print(f"❌ Error: {e}")
        sys.exit(1)

    if not videos:
        print("⚠️  No se encontraron videos.")
        sys.exit(1)

    disponibles   = [v for v in videos if v["disponible"] and v["url"]]
    no_disponibles = [v for v in videos if not v["disponible"] or not v["url"]]

    print(f"\n{'='*40}")
    print(f"📊 RESUMEN")
    print(f"{'='*40}")
    print(f"  Total extraídos    : {len(videos)}")
    print(f"  Disponibles        : {len(disponibles)}")
    if no_disponibles:
        print(f"  No disponibles     : {len(no_disponibles)}")
        for v in no_disponibles:
            print(f"    └ [{v['indice']}] {v['titulo']}")
    else:
        print(f"  ✅ Todos los videos están disponibles.")
    print(f"{'='*40}")

    nombre = guardar_en_txt(videos, playlist_id, titulo)
    print(f"\n💾 Guardado en: {nombre}")

    print("\n--- Vista previa (primeras 5 URLs) ---")
    for v in disponibles[:5]:
        print(f"  {v['url']}")
    if len(disponibles) > 5:
        print(f"  ... y {len(disponibles) - 5} más.")

    print("\n✅ ¡Listo!")


if __name__ == "__main__":
    main()
