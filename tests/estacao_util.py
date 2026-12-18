"""Apoio aos testes da Estação de Monta: cliente Flask e planilha mínima."""
import os
import sqlite3
import tempfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import openpyxl

import app as flask_app_module

RAIZ = Path(__file__).resolve().parent.parent


@contextmanager
def cliente(papel="master"):
    """Test client logado, com banco temporário isolado. Devolve (client, caminho_db)."""
    db_fd, db_path = tempfile.mkstemp(suffix=".db")
    flask_app_module.app.config["TESTING"] = True
    conn = sqlite3.connect(db_path)
    conn.executescript((RAIZ / "schema.sql").read_text(encoding="utf-8"))
    conn.execute(
        "INSERT INTO usuarios (nome, email, senha_hash, papel) VALUES (?, ?, ?, ?)",
        ("Tester", "test@ex.com", "x", papel))
    conn.commit()
    conn.close()

    original = flask_app_module.get_db

    def get_db_test():
        from flask import g
        if "db" not in g:
            g.db = sqlite3.connect(db_path)
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
        return g.db

    flask_app_module.get_db = get_db_test
    try:
        with flask_app_module.app.test_client() as c:
            with c.session_transaction() as sess:
                sess["user_id"] = 1
                sess["user_nome"] = "Tester"
                sess["papel"] = papel
            yield c, db_path
    finally:
        flask_app_module.get_db = original
        os.close(db_fd)
        os.unlink(db_path)


def planilha_minima(caminho, ajuste=None):
    """Gera um .xlsx no layout da planilha da estação, com poucos animais.

    `ajuste(wb)` permite a um teste mexer na planilha antes de salvar.
    """
    wb = openpyxl.Workbook()

    ws = wb.active
    ws.title = "Parâmetros"
    ws.append(["Parâmetros da estação 2026/2027"])
    ws.append(["Meta de prenhez por rodada de IATF", 0.5])
    ws.append(["Do D0 até a IATF", 10])
    ws.append(["Da IATF até o DG (ultrassom)", 30])
    ws.append(["Gestação (dias)", 293])
    ws.append(["Ultrassom (DG) por animal", 12])
    ws.append(["D0", "implante + benzoato"])

    ws = wb.create_sheet("IATF")
    ws.append(["IATF: uma linha por matriz"])
    ws.append([])
    ws.append(["Identificação"])
    ws.append(["Brinco", "Animal", "Nasc.", "Categoria", "Lote IATF", "Doadora",
               "Sêmen principal", "Sêmen reserva", "Doadora: 2º touro", "Situação",
               "Data do parto", "ECC no D0",
               "Data IA", "Touro", "Inseminador", "DG (P/V)",
               "Data IA", "Touro", "Inseminador", "DG (P/V)",
               "Data IA", "Touro", "Inseminador", "DG (P/V)",
               "Touro de repasse", "DG final (P/V)", "Concepção repasse", "Perda gestac. (S)"])

    def matriz(brinco, categoria, lote, principal, *, situacao="Apta", doadora=None,
               r1=(None, None, None), r2=(None, None, None)):
        return [brinco, f"M167 {brinco}", datetime(2020, 9, 1), categoria, lote, doadora,
                principal, "TOURO B", None, situacao, None, None,
                r1[0], r1[1], None, r1[2],
                r2[0], r2[1], None, r2[2],
                None, None, None, None, None, None, None, None]

    ws.append(matriz("A001", "MULTIPARA", "PARIDAD", "TOURO A",
                     r1=(datetime(2026, 10, 30), "TOURO A", "P")))
    ws.append(matriz("A002", "MULTIPARA", "PARIDAD", "TOURO A",
                     r1=("30/102026", "TOURO A", "V"), r2=(datetime(2026, 11, 30), "TOURO B", None)))
    ws.append(matriz("A003", "NOVILHA DESAFIO", "NOVILHAS", "TOURO B",
                     r1=(datetime(2026, 12, 4), "TOURO C", None)))
    ws.append(matriz("A004", "MULTIPARA", "PARIDAD", "TOURO A",
                     r1=(None, "TOURO B", None)))
    ws.append(matriz("A005", "MULTIPARA", "PARIDAD", "TOURO A",
                     r1=(datetime(2023, 10, 30), "TOURO A", None)))
    ws.append(matriz("D001", "MULTIPARA", "DOADORAS", "TOURO A",
                     situacao="Doadora (FIV)", doadora="S"))
    ws.append(matriz("A001", "MULTIPARA", "PARIDAD", "TOURO A"))  # brinco repetido

    ws = wb.create_sheet("Rodadas")
    ws.append(["Rodadas: calendário"])
    ws.append(["Lote"])
    ws.append(["Lote IATF", "Matrizes aptas", "D0"])
    ws.append(["PARIDAD", 4, datetime(2026, 10, 20)])
    ws.append([None])
    ws.append(["Total", 4])
    ws.append([None])
    ws.append(["Conferência: aptas na aba IATF", 4])  # rodapé: não é lote

    ws = wb.create_sheet("Sêmen")
    ws.append(["Sêmen: estoque"])
    cab = ["Touro", "Origem"] + [None] * 4 + ["Estoque inicial (botijão)"] + [None] * 6 \
        + ["Preço por dose (R$)"] + [None] * 7 + ["Fonte do preço"]
    ws.append(cab)

    def touro(nome, estoque, preco):
        linha = [None] * 22
        linha[0], linha[1], linha[6], linha[13], linha[21] = nome, "PRO-MATCH", estoque, preco, "NF 1"
        return linha

    ws.append(touro("TOURO A", 5, 30))
    ws.append(touro("TOURO B", None, 40))
    ws.append(["Total"])

    ws = wb.create_sheet("Protocolo")
    ws.append(["Protocolo: custo"])
    ws.append(["Produto comprado", "No protocolo", "Conteúdo da embalagem", "Medida",
               "Preço líquido da embalagem (R$)", "Preço por medida (R$)", "Dose IATF vaca",
               "Dose IATF novilha", "Dose receptora", "Usos por embalagem (implante)"])
    ws.append(["IMPLANTE", "D0", 1, "un", 50, 50, 1, 1, 1, 1])
    ws.append(["ECG 100 ML", "D8", 100, "ml", 448, 4.48, 1.5, 1, 1.5, 1])
    ws.append(["Custo por animal"])

    ws = wb.create_sheet("Lançamentos")
    ws.append(["Lançamentos: notas"])
    ws.append(["Data", "Categoria", "Etapa", "Descrição", "Fornecedor", "Nº da nota",
               "Quantidade", "Valor unitário (R$)", "Total (R$)", "Pagamento"])
    ws.append([datetime(2026, 10, 8), "Hormônios e implantes", "Geral", "IMPLANTE",
               "Confinar", "85674", 110, 50, 5500, "Boleto"])
    ws.append([None, "Sêmen", "Geral", "TOURO A", "ST Repro", "17310", 100, 30, 3000, "8x"])

    ws = wb.create_sheet("Receptoras")
    ws.append(["Receptoras: cadastro"])
    ws.append(["Brinco", "Animal", "Categoria", "Lote", "Nasc.", "Situação", "D0 do protocolo"])
    ws.append(["R001", "M167 R001", "MULTIPARA", "PARIDAD", datetime(2019, 1, 1), "Apta",
               datetime(2026, 12, 1)])

    ws = wb.create_sheet("TE Aspirações")
    ws.append(["TE: aspirações"])
    ws.append(["Sessão", "Data da aspiração", "Doadora (brinco)", "Animal", "Touro 1", "Touro 2",
               "Touro 3", "Laboratório", "Oócitos totais", "Oócitos viáveis", "Embriões (D7)"])
    ws.append(["OPU-001", datetime(2026, 12, 11), "D001", None, "TOURO A", None, None, "FIVET",
               20, 15, 6, None, None, 2])
    ws.append(["OPU-002", None, None])

    ws = wb.create_sheet("TE Transferências")
    ws.append(["TE: transferências"])
    ws.append(["Data da TE", "Receptora (brinco)", "Sessão OPU", "Doadora",
               "Touro (se a sessão teve 2+)", "Touro do embrião", "Embrião", "Grau",
               "CL da receptora", "DG (P/V)"])
    ws.append([datetime(2026, 12, 18), "R001", "OPU-001", None, None, None, "Fresco", "1", "Bom", None])
    ws.append([datetime(2026, 12, 18), "X999", "OPU-001", None, None, None, "Fresco"])

    if ajuste:
        ajuste(wb)
    wb.save(caminho)
    return caminho
