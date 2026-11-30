"""Script para compilar os 4 arquivos SQLite fonte em um único banco seed resources/bibles_seed.db."""
from __future__ import annotations

import os
import sqlite3
import unicodedata
from pathlib import Path
from typing import Dict, List, Tuple

BASE_DIR = Path(__file__).resolve().parent.parent
SOURCES_DIR = BASE_DIR / "resources" / "bibles_src"
OUTPUT_DB = BASE_DIR / "resources" / "bibles_seed.db"

# Definição canônica dos 66 livros da Bíblia (número, nome padrão, abreviação oficial, testamento)
CANONICAL_BOOKS: List[Tuple[int, str, str, str]] = [
    (1, "Gênesis", "Gn", "VT"),
    (2, "Êxodo", "Êx", "VT"),
    (3, "Levítico", "Lv", "VT"),
    (4, "Números", "Nm", "VT"),
    (5, "Deuteronômio", "Dt", "VT"),
    (6, "Josué", "Js", "VT"),
    (7, "Juízes", "Jz", "VT"),
    (8, "Rute", "Rt", "VT"),
    (9, "1 Samuel", "1Sm", "VT"),
    (10, "2 Samuel", "2Sm", "VT"),
    (11, "1 Reis", "1Rs", "VT"),
    (12, "2 Reis", "2Rs", "VT"),
    (13, "1 Crônicas", "1Cr", "VT"),
    (14, "2 Crônicas", "2Cr", "VT"),
    (15, "Esdras", "Ed", "VT"),
    (16, "Neemias", "Ne", "VT"),
    (17, "Ester", "Et", "VT"),
    (18, "Jó", "Jó", "VT"),
    (19, "Salmos", "Sl", "VT"),
    (20, "Provérbios", "Pv", "VT"),
    (21, "Eclesiastes", "Ec", "VT"),
    (22, "Cânticos", "Ct", "VT"),
    (23, "Isaías", "Is", "VT"),
    (24, "Jeremias", "Jr", "VT"),
    (25, "Lamentações", "Lm", "VT"),
    (26, "Ezequiel", "Ez", "VT"),
    (27, "Daniel", "Dn", "VT"),
    (28, "Oseias", "Os", "VT"),
    (29, "Joel", "Jl", "VT"),
    (30, "Amós", "Am", "VT"),
    (31, "Obadias", "Ob", "VT"),
    (32, "Jonas", "Jn", "VT"),
    (33, "Miqueias", "Mq", "VT"),
    (34, "Naum", "Na", "VT"),
    (35, "Habacuque", "Hc", "VT"),
    (36, "Sofonias", "Sf", "VT"),
    (37, "Ageu", "Ag", "VT"),
    (38, "Zacarias", "Zc", "VT"),
    (39, "Malaquias", "Ml", "VT"),
    (40, "Mateus", "Mt", "NT"),
    (41, "Marcos", "Mc", "NT"),
    (42, "Lucas", "Lc", "NT"),
    (43, "João", "Jo", "NT"),
    (44, "Atos", "At", "NT"),
    (45, "Romanos", "Rm", "NT"),
    (46, "1 Coríntios", "1Co", "NT"),
    (47, "2 Coríntios", "2Co", "NT"),
    (48, "Gálatas", "Gl", "NT"),
    (49, "Efésios", "Ef", "NT"),
    (50, "Filipenses", "Fp", "NT"),
    (51, "Colossenses", "Cl", "NT"),
    (52, "1 Tessalonicenses", "1Ts", "NT"),
    (53, "2 Tessalonicenses", "2Ts", "NT"),
    (54, "1 Timóteo", "1Tm", "NT"),
    (55, "2 Timóteo", "2Tm", "NT"),
    (56, "Tito", "Tt", "NT"),
    (57, "Filemom", "Fm", "NT"),
    (58, "Hebreus", "Hb", "NT"),
    (59, "Tiago", "Tg", "NT"),
    (60, "1 Pedro", "1Pe", "NT"),
    (61, "2 Pedro", "2Pe", "NT"),
    (62, "1 João", "1Jo", "NT"),
    (63, "2 João", "2Jo", "NT"),
    (64, "3 João", "3Jo", "NT"),
    (65, "Judas", "Jd", "NT"),
    (66, "Apocalipse", "Ap", "NT"),
]

# Configuração das versões bíblicas embutidas
EMBEDDED_VERSIONS = [
    {
        "sigla": "ARA",
        "nome": "Almeida Revista e Atualizada",
        "idioma": "pt-BR",
        "embutida": 1,
        "licenca": "Sociedade Bíblica do Brasil (SBB). Traduzida por João Ferreira de Almeida, revista e atualizada no Brasil.",
        "arquivo": "ARA.sqlite",
        "versiculos_esperados": 31104,
    },
    {
        "sigla": "ACF",
        "nome": "Almeida Corrigida Fiel",
        "idioma": "pt-BR",
        "embutida": 1,
        "licenca": "Sociedade Bíblica Trinitariana do Brasil (SBTB). Baseada no Texto Recebido (Textus Receptus).",
        "arquivo": "ACF.sqlite",
        "versiculos_esperados": 31102,
    },
    {
        "sigla": "NAA",
        "nome": "Nova Almeida Atualizada",
        "idioma": "pt-BR",
        "embutida": 1,
        "licenca": "Sociedade Bíblica do Brasil (SBB). Revisão profunda e contemporânea do clássico texto de Almeida.",
        "arquivo": "NAA.sqlite",
        "versiculos_esperados": 31105,
    },
    {
        "sigla": "NVI",
        "nome": "Nova Versão Internacional",
        "idioma": "pt-BR",
        "embutida": 1,
        "licenca": "Biblica, Inc. / Editora Vida. Tradução moderna e dinâmica diretamente das línguas originais (hebraico, aramaico e grego).",
        "arquivo": "NVI.sqlite",
        "versiculos_esperados": 31105,
    },
]


def strip_accents(text: str) -> str:
    """Normaliza texto removendo acentos e pontuação para busca."""
    nfkd = unicodedata.normalize("NFKD", text.lower())
    clean = "".join(c for c in nfkd if not unicodedata.combining(c))
    for char in [".", ",", "-", ":", ";", "_", " "]:
        clean = clean.replace(char, "")
    return clean


def generate_aliases_for_books() -> List[Tuple[int, str]]:
    """Gera lista de apelidos sem acento e variações comuns para busca inteligente."""
    aliases_set: set[Tuple[int, str]] = set()

    extra_custom_aliases: Dict[int, List[str]] = {
        1: ["genesis", "gn", "gen", "genes"],
        2: ["exodo", "ex", "exo"],
        3: ["levitico", "lv", "lev"],
        4: ["numeros", "nm", "num"],
        5: ["deuteronomio", "dt", "deut"],
        6: ["josue", "js", "jos"],
        7: ["juizes", "jz", "juiz"],
        8: ["rute", "rt", "rut"],
        9: ["1samuel", "1sm", "1sam", "isamuel", "ism", "primeirosamuel"],
        10: ["2samuel", "2sm", "2sam", "iisamuel", "iism", "segundosamuel"],
        11: ["1reis", "1rs", "ireis", "irs", "primeiroreis"],
        12: ["2reis", "2rs", "iireis", "iirs", "segundoreis"],
        13: ["1cronicas", "1cr", "icronicas", "icr", "primeirocronicas"],
        14: ["2cronicas", "2cr", "iicronicas", "iicr", "segundocronicas"],
        15: ["esdras", "ed", "esd"],
        16: ["neemias", "ne", "neem"],
        17: ["ester", "et", "est"],
        18: ["job", "livrodejo"],
        19: ["salmos", "salmo", "sl", "psalms", "psalm", "ps"],
        20: ["proverbios", "proverbio", "pv", "prov"],
        21: ["eclesiastes", "ec", "ecl"],
        22: ["canticos", "cantares", "ct", "cantico"],
        23: ["isaias", "is", "isa"],
        24: ["jeremias", "jr", "jer"],
        25: ["lamentacoes", "lm", "lam", "lamentacoesdejeremias"],
        26: ["ezequiel", "ez", "ezeq"],
        27: ["daniel", "dn", "dan"],
        28: ["oseias", "os"],
        29: ["joel", "jl"],
        30: ["amos", "am"],
        31: ["obadias", "ob"],
        32: ["jonas", "jn", "jon"],
        33: ["miqueias", "mq", "miq"],
        34: ["naum", "na"],
        35: ["habacuque", "hc", "hab"],
        36: ["sofonias", "sf", "sof"],
        37: ["ageu", "ag"],
        38: ["zacarias", "zc", "zac"],
        39: ["malaquias", "ml", "mal"],
        40: ["mateus", "mt", "mat"],
        41: ["marcos", "mc", "mar"],
        42: ["lucas", "lc", "luc"],
        43: ["joao", "jo", "john"],
        44: ["atos", "at", "atosdosapostolos"],
        45: ["romanos", "rm", "rom"],
        46: ["1corintios", "1co", "1cor", "icorintios", "ico", "primeiracorintios"],
        47: ["2corintios", "2co", "2cor", "iicorintios", "iico", "segundacorintios"],
        48: ["galatas", "gl", "gal"],
        49: ["efesios", "ef", "efe"],
        50: ["filipenses", "fp", "fil", "phil"],
        51: ["colossenses", "cl", "col"],
        52: ["1tessalonicenses", "1ts", "1tess", "itessalonicenses", "its"],
        53: ["2tessalonicenses", "2ts", "2tess", "iitessalonicenses", "iits"],
        54: ["1timoteo", "1tm", "1tim", "itimoteo", "itm"],
        55: ["2timoteo", "2tm", "2tim", "iitimoteo", "iitm"],
        56: ["tito", "tt"],
        57: ["filemom", "fm", "flm", "filem"],
        58: ["hebreus", "hb", "heb"],
        59: ["tiago", "tg", "tiag"],
        60: ["1pedro", "1pe", "ipedro", "ipe", "primeirapedro"],
        61: ["2pedro", "2pe", "iipedro", "iipe", "segundapedro"],
        62: ["1joao", "1jo", "ijoao", "ijo", "primeirajoao"],
        63: ["2joao", "2jo", "iijoao", "iijo", "segundajoao"],
        64: ["3joao", "3jo", "iiijoao", "iiijo", "terceirajoao"],
        65: ["judas", "jd", "jud"],
        66: ["apocalipse", "ap", "apoc", "revelation", "rev"],
    }

    # Livros prioritários na inserção de apelidos
    for num, name, abbrev, _ in CANONICAL_BOOKS:
        if num != 18:  # Jó usa 'job' para não conflitar 'jo' de João (43)
            aliases_set.add((num, strip_accents(name)))
            aliases_set.add((num, strip_accents(abbrev)))
        else:
            aliases_set.add((18, "job"))
            aliases_set.add((18, "livrodejo"))

        if num in extra_custom_aliases:
            for extra in extra_custom_aliases[num]:
                aliases_set.add((num, strip_accents(extra)))

    return sorted(list(aliases_set))


def build_seed() -> None:
    print(f"=== Iniciando geração da semente de Bíblias em: {OUTPUT_DB} ===")

    if OUTPUT_DB.exists():
        OUTPUT_DB.unlink()

    conn_out = sqlite3.connect(OUTPUT_DB)
    cur_out = conn_out.cursor()

    # Cria esquema do seed
    cur_out.execute("PRAGMA foreign_keys = ON;")
    cur_out.execute("""
    CREATE TABLE biblia_versoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        sigla TEXT NOT NULL UNIQUE,
        idioma TEXT DEFAULT 'pt-BR',
        embutida INTEGER DEFAULT 1,
        licenca TEXT
    );
    """)

    cur_out.execute("""
    CREATE TABLE biblia_livros (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        versao_id INTEGER NOT NULL REFERENCES biblia_versoes(id) ON DELETE CASCADE,
        numero INTEGER NOT NULL,
        nome TEXT NOT NULL,
        abreviacao TEXT NOT NULL,
        testamento TEXT NOT NULL
    );
    """)
    cur_out.execute("CREATE INDEX idx_seed_livros ON biblia_livros (versao_id, numero);")

    cur_out.execute("""
    CREATE TABLE biblia_livros_apelidos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        livro_numero INTEGER NOT NULL,
        apelido TEXT NOT NULL UNIQUE
    );
    """)
    cur_out.execute("CREATE INDEX idx_seed_apelidos ON biblia_livros_apelidos (apelido);")

    cur_out.execute("""
    CREATE TABLE biblia_versiculos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        livro_id INTEGER NOT NULL REFERENCES biblia_livros(id) ON DELETE CASCADE,
        capitulo INTEGER NOT NULL,
        versiculo INTEGER NOT NULL,
        texto TEXT NOT NULL
    );
    """)
    cur_out.execute("CREATE INDEX idx_seed_versiculos ON biblia_versiculos (livro_id, capitulo, versiculo);")

    # 1. Popula tabela global de apelidos
    aliases = generate_aliases_for_books()
    cur_out.executemany(
        "INSERT OR IGNORE INTO biblia_livros_apelidos (livro_numero, apelido) VALUES (?, ?);",
        aliases,
    )
    print(f"-> {len(aliases)} apelidos canônicos inseridos.")

    # 2. Processa cada versão fonte
    counts_summary = {}

    for v_info in EMBEDDED_VERSIONS:
        src_path = SOURCES_DIR / v_info["arquivo"]
        if not src_path.exists():
            raise FileNotFoundError(f"Arquivo fonte não encontrado: {src_path}")

        print(f"\nProcessando {v_info['sigla']} ({src_path.name})...")
        cur_out.execute(
            """
            INSERT INTO biblia_versoes (nome, sigla, idioma, embutida, licenca)
            VALUES (?, ?, ?, ?, ?);
            """,
            (v_info["nome"], v_info["sigla"], v_info["idioma"], v_info["embutida"], v_info["licenca"]),
        )
        versao_id = cur_out.lastrowid

        # Insere os 66 livros normalizados para esta versão
        livro_id_map: Dict[int, int] = {}  # numero (1..66) -> novo livro_id
        for numero, nome, abbrev, testamento in CANONICAL_BOOKS:
            cur_out.execute(
                """
                INSERT INTO biblia_livros (versao_id, numero, nome, abreviacao, testamento)
                VALUES (?, ?, ?, ?, ?);
                """,
                (versao_id, numero, nome, abbrev, testamento),
            )
            livro_id_map[numero] = cur_out.lastrowid

        # Lê versículos da fonte SQLite
        conn_src = sqlite3.connect(src_path)
        cur_src = conn_src.cursor()

        # Valida contagem de livros na fonte
        cur_src.execute("SELECT count(*) FROM book;")
        src_books_count = cur_src.fetchone()[0]
        if src_books_count != 66:
            raise ValueError(f"Fonte {v_info['sigla']} contém {src_books_count} livros, esperava-se 66.")

        # Extrai versículos
        cur_src.execute("SELECT book_id, chapter, verse, text FROM verse ORDER BY id ASC;")
        verses_rows = cur_src.fetchall()
        conn_src.close()

        total_verses = len(verses_rows)
        print(f"   Versículos lidos na fonte: {total_verses}")
        if total_verses != v_info["versiculos_esperados"]:
            raise ValueError(
                f"Contagem incorreta de versículos para {v_info['sigla']}: "
                f"encontrado {total_verses}, esperado {v_info['versiculos_esperados']}."
            )

        # Prepara inserção em lote
        batch = [
            (livro_id_map[row[0]], row[1], row[2], row[3].strip())
            for row in verses_rows
        ]
        cur_out.executemany(
            """
            INSERT INTO biblia_versiculos (livro_id, capitulo, versiculo, texto)
            VALUES (?, ?, ?, ?);
            """,
            batch,
        )

        counts_summary[v_info["sigla"]] = {
            "livros": 66,
            "versiculos": total_verses,
        }

    conn_out.commit()

    # 3. Verificação de integridade pós-geração
    print("\n=== Executando Verificação Automática ===")
    for v_info in EMBEDDED_VERSIONS:
        sigla = v_info["sigla"]
        cur_out.execute("SELECT id FROM biblia_versoes WHERE sigla = ?;", (sigla,))
        v_id = cur_out.fetchone()[0]

        # Contagem de livros
        cur_out.execute("SELECT count(*) FROM biblia_livros WHERE versao_id = ?;", (v_id,))
        b_cnt = cur_out.fetchone()[0]
        assert b_cnt == 66, f"Falha na verificação de livros para {sigla}"

        # Contagem de versículos
        cur_out.execute(
            """
            SELECT count(*) FROM biblia_versiculos v
            JOIN biblia_livros l ON l.id = v.livro_id
            WHERE l.versao_id = ?;
            """,
            (v_id,),
        )
        v_cnt = cur_out.fetchone()[0]
        assert v_cnt == v_info["versiculos_esperados"], f"Falha na verificação de versículos para {sigla}"

        # Validação de João 3:16
        cur_out.execute(
            """
            SELECT v.texto FROM biblia_versiculos v
            JOIN biblia_livros l ON l.id = v.livro_id
            WHERE l.versao_id = ? AND l.numero = 43 AND v.capitulo = 3 AND v.versiculo = 16;
            """,
            (v_id,),
        )
        j316 = cur_out.fetchone()
        assert j316 and len(j316[0]) > 10, f"João 3:16 não encontrado ou vazio em {sigla}"
        print(f"✅ {sigla}: 66 Livros | {v_cnt} Versículos | João 3:16: \"{j316[0][:45]}...\"")

    conn_out.close()

    file_size_mb = OUTPUT_DB.stat().st_size / (1024 * 1024)
    print(f"\n🎉 Semente gerada com sucesso: {OUTPUT_DB} ({file_size_mb:.2f} MB)")


if __name__ == "__main__":
    build_seed()
