"""Utilitário manual para tratamento de imagens via Higgsfield.

Não é chamado por nenhum endpoint — é rodado pelo Ubirajara localmente
quando ele quiser regerar as 4 imagens hero da revista (capa,
panorâmica da fazenda, close Nelore, contracapa).

Como usar:
    1. Coloque a foto bruta em revista/static/raw/<nome>.jpg
    2. Chame: python -m revista.higgsfield_util
    3. Resultado em revista/static/<destino>.jpg
"""
from pathlib import Path

PROMPTS = {
    "capa_hero.jpg": (
        "Editorial magazine cover photography, Nelore cattle in Brazilian "
        "pasture, Espírito Santo mountains backdrop, golden hour cinematic "
        "lighting, high contrast, premium livestock catalog aesthetic, "
        "professional photography, sharp focus on cattle, 35mm lens look, "
        "no logos, no text, no AI artifacts"
    ),
    "fazenda_pano.jpg": (
        "Wide panoramic photograph of Brazilian cattle farm in Espírito "
        "Santo, natural daylight, green pastures, mountains in distance, "
        "documentary realism, no retouching, professional landscape "
        "photography"
    ),
    "nelore_close.jpg": (
        "Tight close-up portrait of Nelore bull head, visible ear tag, "
        "shallow depth of field with blurred pasture background, "
        "technical livestock photography, sharp detail on face and horns"
    ),
    "contracapa_bg.jpg": (
        "Moody landscape photograph of Brazilian farm at dusk, "
        "silhouettes of cattle against sky, dark tones, dramatic clouds, "
        "wide horizontal composition with empty space for overlay text"
    ),
}

RAW_DIR = Path(__file__).parent / "static" / "raw"
OUT_DIR = Path(__file__).parent / "static"


def listar_pendentes() -> list[Path]:
    """Lista fotos em static/raw/ que ainda não têm versão tratada."""
    if not RAW_DIR.exists():
        return []
    return sorted(RAW_DIR.glob("*.jp*g"))


def main():
    pendentes = listar_pendentes()
    if not pendentes:
        print("Nenhuma foto em revista/static/raw/.")
        print("Coloque as fotos brutas lá e rode de novo.")
    else:
        print(f"Fotos brutas encontradas: {len(pendentes)}")
        for p in pendentes:
            print(f"  - {p.name}")

    print()
    print("Prompts pré-definidos:")
    for nome, prompt in PROMPTS.items():
        print(f"\n## {nome}\n{prompt}")

    print()
    print("Para executar via Higgsfield (MCP):")
    print("  1. media_upload da foto bruta")
    print("  2. generate_image com o prompt correspondente acima")
    print("  3. Download do resultado e salvar como revista/static/<nome>")
    print()
    print("Higgsfield NÃO é chamado automaticamente daqui — execute via "
          "ferramentas MCP no chat com o assistente.")


if __name__ == "__main__":
    main()
