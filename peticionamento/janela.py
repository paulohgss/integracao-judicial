"""Janelas simples (tkinter, já vem com o Python) para o OTP, a confirmação do protocolo e os
avisos de sucesso/erro. Se não houver interface gráfica, ou com PJE_SEM_JANELA=1, quem chama
cai para o terminal."""

from __future__ import annotations

import os
import re

TITULO = "PJe TRF5 — Protocolo"


_DISPONIVEL: bool | None = None


def disponivel() -> bool:
    """Há interface gráfica? (testa criar uma janela de verdade, uma vez só)."""
    global _DISPONIVEL
    if os.environ.get("PJE_SEM_JANELA"):
        return False
    if _DISPONIVEL is None:
        try:
            import tkinter as tk
            r = tk.Tk()
            r.withdraw()
            r.destroy()
            _DISPONIVEL = True
        except Exception:
            _DISPONIVEL = False
    return _DISPONIVEL


def _raiz():
    import tkinter as tk
    root = tk.Tk()
    root.title(TITULO)
    root.attributes("-topmost", True)   # aparece por cima do terminal e do navegador
    root.resizable(False, False)
    return root


def _centralizar(root):
    root.update_idletasks()
    w, h = root.winfo_width(), root.winfo_height()
    x = (root.winfo_screenwidth() - w) // 2
    y = (root.winfo_screenheight() - h) // 3
    root.geometry(f"+{x}+{y}")
    root.lift()
    root.focus_force()


def pedir_otp(mensagem: str = "Código do autenticador (OTP):", _auto: str | None = None) -> str | None:
    """Janela com um campo de 6 a 8 dígitos. Devolve o código ou None se cancelar."""
    import tkinter as tk
    root = _raiz()
    res: dict = {"v": None}
    frm = tk.Frame(root, padx=20, pady=16)
    frm.pack()
    tk.Label(frm, text="Login no PJe TRF5 1º grau", font=("Segoe UI", 11, "bold")).pack(anchor="w")
    tk.Label(frm, text=mensagem, font=("Segoe UI", 10)).pack(anchor="w", pady=(8, 4))
    var = tk.StringVar()
    ent = tk.Entry(frm, textvariable=var, font=("Consolas", 20), width=10, justify="center")
    ent.pack(pady=4)
    aviso = tk.Label(frm, text="", fg="#b00020", font=("Segoe UI", 9))
    aviso.pack()

    def ok(*_):
        v = re.sub(r"\D", "", var.get())
        if not re.fullmatch(r"\d{6,8}", v):
            aviso.config(text="Digite os 6 dígitos do autenticador.")
            return
        res["v"] = v
        root.destroy()

    bts = tk.Frame(frm)
    bts.pack(pady=(8, 0))
    tk.Button(bts, text="Entrar", width=12, command=ok, default="active").pack(side="left", padx=4)
    tk.Button(bts, text="Cancelar", width=12, command=root.destroy).pack(side="left", padx=4)
    root.bind("<Return>", ok)
    root.bind("<Escape>", lambda *_: root.destroy())
    _centralizar(root)
    ent.focus_set()
    if _auto is not None:
        root.after(300, lambda: (var.set(_auto), ok()))
    root.mainloop()
    return res["v"]


def confirmar_protocolo(detalhes: str, _auto: str | None = None) -> str:
    """Mostra o resumo e a conferência; só devolve 'PROTOCOLAR' se a pessoa digitar exatamente."""
    import tkinter as tk
    from tkinter import scrolledtext
    root = _raiz()
    res = {"v": ""}
    frm = tk.Frame(root, padx=16, pady=12)
    frm.pack()
    tk.Label(frm, text="Conferir antes de assinar e protocolar",
             font=("Segoe UI", 12, "bold")).pack(anchor="w")
    txt = scrolledtext.ScrolledText(frm, width=100, height=26, wrap="word", font=("Consolas", 9))
    txt.insert("1.0", detalhes)
    txt.config(state="disabled")
    txt.pack(pady=8)
    tk.Label(frm, text="O protocolo é irreversível. Para assinar os documentos com o certificado e "
                       "protocolar, digite PROTOCOLAR:", font=("Segoe UI", 10)).pack(anchor="w")
    var = tk.StringVar()
    ent = tk.Entry(frm, textvariable=var, font=("Consolas", 14), width=16)
    ent.pack(anchor="w", pady=4)
    bts = tk.Frame(frm)
    bts.pack(anchor="e", pady=(6, 0))
    bt = tk.Button(bts, text="Assinar e protocolar", width=20, state="disabled")
    bt.pack(side="left", padx=4)
    tk.Button(bts, text="Sair sem protocolar", width=20, command=root.destroy).pack(side="left", padx=4)

    def mudou(*_):
        bt.config(state="normal" if var.get().strip() == "PROTOCOLAR" else "disabled")

    def ok(*_):
        if var.get().strip() == "PROTOCOLAR":
            res["v"] = "PROTOCOLAR"
            root.destroy()

    var.trace_add("write", mudou)
    bt.config(command=ok)
    root.bind("<Return>", ok)
    root.bind("<Escape>", lambda *_: root.destroy())
    _centralizar(root)
    ent.focus_set()
    if _auto is not None:
        root.after(300, lambda: (var.set(_auto), ok() if _auto == "PROTOCOLAR" else root.destroy()))
    root.mainloop()
    return res["v"]


def aviso(titulo: str, mensagem: str, erro: bool = False, _auto: bool = False):
    """Mensagem de sucesso ou de erro, com o texto selecionável (dá para copiar o número)."""
    import tkinter as tk
    root = _raiz()
    frm = tk.Frame(root, padx=18, pady=14)
    frm.pack()
    cor = "#b00020" if erro else "#1b5e20"
    tk.Label(frm, text=("✖ " if erro else "✔ ") + titulo, fg=cor,
             font=("Segoe UI", 13, "bold")).pack(anchor="w")
    linhas = min(max(mensagem.count("\n") + 2, 3), 18)
    txt = tk.Text(frm, width=90, height=linhas, wrap="word", font=("Segoe UI", 10),
                  relief="flat", bg=root.cget("bg"))
    txt.insert("1.0", mensagem)
    txt.config(state="disabled")
    txt.pack(pady=8)
    tk.Button(frm, text="OK", width=12, command=root.destroy).pack(anchor="e")
    root.bind("<Return>", lambda *_: root.destroy())
    root.bind("<Escape>", lambda *_: root.destroy())
    _centralizar(root)
    if _auto:
        root.after(300, root.destroy)
    root.mainloop()
