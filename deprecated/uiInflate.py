"""
uiInflate.py  –  India Economic Dashboard
Tabs: Calculator | Inflation History | USD/INR History
"""
import tkinter as tk
from tkinter import ttk, messagebox
import json, sys, os
from matplotlib.figure import Figure
from charts import make_canvas, draw_inflation, draw_fx
from inflation import convert_price_based_on_inflation

# ── Path resolution & Writable Data Directory ─────────────────────────────────
import shutil
from data_cache import DataCacheManager
from data_sources import merge_inflation_sources

if hasattr(sys, '_MEIPASS'):
    BASE_DIR = sys._MEIPASS
    EXE_DIR = os.path.dirname(sys.executable)
    DATA_DIR = os.path.join(EXE_DIR, "data")
    # Copy default bundled database to writable exe directory on first run
    if not os.path.exists(DATA_DIR):
        try:
            shutil.copytree(os.path.join(sys._MEIPASS, "data"), DATA_DIR)
        except Exception:
            # Fallback if the exe directory is not writable
            DATA_DIR = os.path.join(sys._MEIPASS, "data")
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    DATA_DIR = os.path.join(BASE_DIR, "data")

# Initialize Cache Manager
cache_mgr = DataCacheManager(DATA_DIR)

infl_raw = []
infl_data = {}
fx_raw = []
fx_data = {}
INFL_YEARS = []
FX_YEARS = []

def load_ui_data_from_cache():
    global infl_raw, infl_data, fx_raw, fx_data, INFL_YEARS, FX_YEARS
    wb_infl = cache_mgr.get("inflation_rates") or []
    imf_infl = cache_mgr.get("imf_weo_inflation") or []
    
    # Merge inflation sources for 2025 actual/estimate support
    infl_raw = merge_inflation_sources(wb_infl, imf_infl)
    infl_data = {e['Year']: e['InflationRate'] for e in infl_raw}
    
    # FX rates are saved as a list of dicts in versioned cache
    fx_raw = cache_mgr.get("usd_inr_rates") or []
    fx_data = {e['Year']: e for e in fx_raw}
    
    INFL_YEARS = sorted(infl_data.keys())
    FX_YEARS = sorted(fx_data.keys())

# Load data on startup
load_ui_data_from_cache()

# ── API Background Sync ───────────────────────────────────────────────────────
from api_sync import start_background_sync

def reload_ui_data():
    try:
        load_ui_data_from_cache()
        print("Main dashboard successfully refreshed with newly synced REST API data.")
    except Exception as e:
        print(f"Error reloading synced data: {e}")

def run_gui():
    # Start background sync
    start_background_sync(os.path.dirname(DATA_DIR), reload_ui_data)

    # ── Colors ────────────────────────────────────────────────────────────────────
    BG       = '#f1f5f9'
    CARD_BG  = '#ffffff'
    BORDER   = '#cbd5e1'
    ACCENT   = '#2563eb'
    RED      = '#dc2626'
    GREEN    = '#16a34a'
    GREY     = '#64748b'
    TEXT     = '#0f172a'
    SUBTEXT  = '#64748b'

    # ── Root ─────────────────────────────────────────────────────────────────────
    root = tk.Tk()
    root.title("India Economic Dashboard — Inflation & FX")
    root.geometry("960x660")
    root.configure(bg=BG)
    root.resizable(True, True)

    style = ttk.Style()
    style.theme_use('clam')
    style.configure('.',             background=BG, foreground=TEXT, font=('Helvetica', 10))
    style.configure('TFrame',        background=BG)
    style.configure('TLabel',        background=BG, foreground=TEXT)
    style.configure('TRadiobutton',  background=BG)
    style.configure('TNotebook',     background=BG, borderwidth=0)
    style.configure('TNotebook.Tab', font=('Helvetica', 10, 'bold'), padding=[18, 6])
    style.configure('TButton',       font=('Helvetica', 10, 'bold'), padding=6)

    notebook = ttk.Notebook(root)
    notebook.pack(fill='both', expand=True, padx=12, pady=10)

    # ── UI helpers ────────────────────────────────────────────────────────────────
    def card(parent, row, col, title="", rowspan=1, colspan=1):
        """Bordered card frame placed in a grid."""
        outer = tk.Frame(parent, bg=BORDER, padx=1, pady=1)
        outer.grid(row=row, column=col, rowspan=rowspan, columnspan=colspan,
                   sticky='nsew', padx=5, pady=5)
        inner = tk.Frame(outer, bg=CARD_BG, padx=14, pady=10)
        inner.pack(fill='both', expand=True)
        if title:
            tk.Label(inner, text=title, font=('Helvetica', 8, 'bold'),
                     fg=SUBTEXT, bg=CARD_BG).pack(anchor='w', pady=(0, 6))
        return inner

    def sep(parent):
        tk.Frame(parent, bg=BORDER, height=1).pack(fill='x', pady=6)

    def field(parent, label, default, width=10):
        f = tk.Frame(parent, bg=BG); f.pack(side='left', padx=8)
        tk.Label(f, text=label, font=('Helvetica', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(anchor='w')
        e = ttk.Entry(f, width=width); e.pack(); e.insert(0, default)
        return e

    def big_lbl(parent, txt='', color=TEXT, size=14):
        return tk.Label(parent, text=txt, font=('Helvetica', size, 'bold'),
                        fg=color, bg=CARD_BG)

    def small_lbl(parent, txt='', color=SUBTEXT):
        return tk.Label(parent, text=txt, font=('Helvetica', 9),
                        fg=color, bg=CARD_BG)

    def ctrl_row(parent, lbl_text, entry_default, btn_text, btn_cmd, width=6):
        f = tk.Frame(parent, bg=BG); f.pack(fill='x', padx=14, pady=(12, 4))
        tk.Label(f, text='From:', font=('Helvetica', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(side='left', padx=(0,3))
        ef = ttk.Entry(f, width=width); ef.pack(side='left'); ef.insert(0, entry_default[0])
        tk.Label(f, text='To:', font=('Helvetica', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(side='left', padx=(10,3))
        et = ttk.Entry(f, width=width); et.pack(side='left'); et.insert(0, entry_default[1])
        ttk.Button(f, text=btn_text, command=btn_cmd, width=14).pack(side='left', padx=12)
        avg_lbl = tk.Label(f, text='', font=('Helvetica', 9, 'bold'), fg=ACCENT, bg=BG)
        avg_lbl.pack(side='left')
        return ef, et, avg_lbl


    # ════════════════════════════════════════════════════════════════════════════
    # TAB 1 — COMBINED CALCULATOR
    # ════════════════════════════════════════════════════════════════════════════
    t1 = ttk.Frame(notebook, padding=0)
    notebook.add(t1, text='  Calculator  ')

    # Input row
    inp = tk.Frame(t1, bg=BG); inp.pack(fill='x', padx=14, pady=(14, 6))
    e_amt   = field(inp, "Amount (INR)", "10000", 14)
    e_from  = field(inp, "From Year",    "2000",   8)
    e_to    = field(inp, "To Year",      "2024",   8)

    # FX direction
    fxd_f = tk.Frame(inp, bg=BG); fxd_f.pack(side='left', padx=8)
    tk.Label(fxd_f, text="FX Direction", font=('Helvetica', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(anchor='w')
    fx_dir = tk.StringVar(value='USD_TO_INR')
    ttk.Radiobutton(fxd_f, text="USD→INR", variable=fx_dir, value='USD_TO_INR').pack(anchor='w')
    ttk.Radiobutton(fxd_f, text="INR→USD", variable=fx_dir, value='INR_TO_USD').pack(anchor='w')

    btn_f = tk.Frame(inp, bg=BG); btn_f.pack(side='left', padx=16)
    tk.Label(btn_f, text=' ', bg=BG).pack()
    ttk.Button(btn_f, text="Calculate", command=lambda: do_calc(), width=14).pack()

    # 3-column result grid
    rg = tk.Frame(t1, bg=BG); rg.pack(fill='both', expand=True, padx=14, pady=6)
    for c in range(3): rg.columnconfigure(c, weight=1)
    rg.rowconfigure(0, weight=1)

    # Card 1 – Inflation
    c1 = card(rg, 0, 0, "INFLATION IMPACT  (India CPI)")
    c1_from = small_lbl(c1); c1_from.pack(anchor='w')
    c1_to   = small_lbl(c1, color=TEXT); c1_to.pack(anchor='w')
    sep(c1)
    c1_big  = big_lbl(c1, color=ACCENT, size=22); c1_big.pack()
    c1_sub  = small_lbl(c1); c1_sub.pack(pady=(2, 0))
    c1_yrs  = small_lbl(c1); c1_yrs.pack()

    # Card 2 – FX Rate
    c2 = card(rg, 0, 1, "USD / INR RATE CHANGE")
    c2_r1   = small_lbl(c2); c2_r1.pack(anchor='w')
    c2_r2   = small_lbl(c2, color=TEXT); c2_r2.pack(anchor='w')
    sep(c2)
    c2_inr  = big_lbl(c2, size=18); c2_inr.pack()
    c2_pct  = small_lbl(c2); c2_pct.pack(pady=(2, 0))
    c2_trnd = small_lbl(c2); c2_trnd.pack()

    # Card 3 – Combined
    c3 = card(rg, 0, 2, "COMBINED PURCHASING POWER")
    c3_a    = small_lbl(c3); c3_a.pack(anchor='w')
    c3_b    = small_lbl(c3, color=TEXT); c3_b.pack(anchor='w')
    sep(c3)
    c3_big  = big_lbl(c3, size=18); c3_big.pack()
    c3_pct  = small_lbl(c3); c3_pct.pack(pady=(2, 0))
    c3_note = tk.Label(c3, text='', font=('Helvetica', 8), fg=SUBTEXT,
                       bg=CARD_BG, wraplength=240, justify='left')
    c3_note.pack(pady=(4, 0), anchor='w')

    def do_calc():
        try:
            amt     = float(e_amt.get())
            yr_from = int(e_from.get())
            yr_to   = int(e_to.get())
        except ValueError:
            messagebox.showerror("Invalid Input", "Enter valid numbers."); return
        if yr_from >= yr_to:
            messagebox.showerror("Error", "To Year must be greater than From Year."); return

        # Inflation
        inflated   = convert_price_based_on_inflation(amt, yr_from, yr_to)
        factor     = round(inflated / amt, 3)                          # e.g. 4.183
        real_worth = round(amt / factor, 2)                            # e.g. 239.23  ← depreciated value
        depr_pct   = round((real_worth - amt) / amt * 100, 2)         # e.g. -76.10% ← loss
        infl_pct   = round((inflated - amt) / amt * 100, 2)           # e.g. +318%   ← reference

        c1_from.config(text=f"INR {amt:,.2f}  in  {yr_from}  (original)")
        c1_to.config(  text=f"Real worth in {yr_to}  :  INR {real_worth:,.2f}  \u2193")
        c1_big.config( text=f"{depr_pct:.2f}%", fg=RED)
        c1_sub.config( text=f"Purchasing power LOST  |  Inflation: {factor}\u00d7")
        c1_yrs.config( text=f"(Need INR {inflated:,.2f} in {yr_to} for same buying power)")

        # FX
        df = fx_data.get(yr_from); dt = fx_data.get(yr_to)
        if df and dt:
            rf, rt    = df['Rate'], dt['Rate']
            rate_diff = round(rt - rf, 2)
            rate_pct  = round(rate_diff / rf * 100, 2)
            trend     = "INR Depreciation" if rate_diff > 0 else "INR Appreciation"
            diff_col  = RED if rate_diff > 0 else GREEN

            # ── USD values flowing from real_worth (inflation-eroded amount) ──────
            usd_orig    = round(amt        / rf, 2)   # USD value of original INR in yr_from
            usd_real    = round(real_worth / rt, 2)   # USD value of inflation-eroded INR in yr_to
            usd_fx_only = round(amt        / rt, 2)   # USD if only FX changed (held INR, no infl. adj)
            comb_loss   = round((usd_real - usd_orig) / usd_orig * 100, 2)
            comb_col    = RED if comb_loss < 0 else GREEN

            # ── Card 2: USD/INR Rate ──────────────────────────────────────────────
            c2_r1.config( text=f"1 USD = INR {rf:.2f}   ({yr_from})")
            c2_r2.config( text=f"1 USD = INR {rt:.2f}   ({yr_to})")
            c2_inr.config(text=f"INR {rate_diff:+.2f} / USD", fg=diff_col)
            c2_pct.config(text=f"Rate change: {rate_pct:+.2f}%   |   {trend}")
            c2_trnd.config(
                text=(f"Real USD worth: USD {usd_orig:,.2f} ({yr_from}) "
                      f"\u2192 USD {usd_real:,.2f} ({yr_to})   [{comb_loss:.2f}%]"),
                fg=comb_col)

            # ── Card 3: Compound chain depiction ─────────────────────────────────
            inr_real_usd   = round(real_worth / rt, 2)     # real INR → USD today
            usd_in_inr_now = round(usd_orig * rt, 2)       # held USD → INR today
            usd_advantage  = round(usd_in_inr_now / real_worth, 2)

            # Multiplier breakdown: shows HOW the two effects compound
            infl_mult  = round(1 / factor, 4)              # fraction surviving inflation
            fx_mult    = round(rf / rt, 4)                 # fraction surviving FX shift
            comb_mult  = round(infl_mult * fx_mult, 4)     # combined survival fraction
            comb_pct   = round(comb_mult * 100, 2)         # % of original USD value that remains

            # Row A: the full erosion chain (INR holder)
            c3_a.config(text=(
                f"INR {amt:,.0f}"
                f"  \u2192[\u00f7{factor} infl]\u2192  INR {real_worth:,.2f}"
                f"  \u2192[\u00f7{rt:.2f} FX]\u2192  USD {inr_real_usd:,.2f}"))

            # Row B: USD holder (no inflation hit, FX works in favour for INR conversion)
            c3_b.config(text=(
                f"USD {usd_orig:,.2f} held"
                f"  \u2192[no infl loss]\u2192  USD {usd_orig:,.2f}"
                f"  \u2192[\u00d7{rt:.2f} FX]\u2192  INR {usd_in_inr_now:,.2f}"))

            # Big: combined real USD loss %
            c3_big.config(text=f"{comb_loss:.2f}%", fg=comb_col)

            # Sub: the compound multiplier formula
            c3_pct.config(text=(
                f"(1\u00f7{factor})\u00d7({rf:.2f}\u00f7{rt:.2f})"
                f" = {infl_mult}\u00d7{fx_mult} = {comb_mult}"
                f"  \u2192  only {comb_pct}% of original USD value survives"))

            # Note: plain-language summary
            c3_note.config(text=(
                f"Inflation alone eats {round((1-infl_mult)*100,2):.2f}% of domestic value.  "
                f"FX shift cuts dollar value by {round((1-fx_mult)*100,2):.2f}%.  "
                f"Together they compound to {comb_loss:.2f}% real USD loss.  "
                f"Holding USD gives {usd_advantage}\u00d7 more INR value in {yr_to}."))

        else:
            for w in (c2_r1, c2_r2, c2_inr, c2_pct, c2_trnd,
                      c3_a,  c3_b,  c3_big, c3_pct, c3_note):
                w.config(text="No FX data" if w in (c2_r1,) else "")


    # ════════════════════════════════════════════════════════════════════════════
    # TAB 2 — INFLATION HISTORY CHART
    # ════════════════════════════════════════════════════════════════════════════
    t2 = ttk.Frame(notebook, padding=0)
    notebook.add(t2, text='  Inflation History  ')

    i_fig = Figure(figsize=(9.4, 5.2), dpi=92)
    i_ax  = i_fig.add_subplot(111)

    def update_infl():
        try:
            yf = int(if_e.get()); yt = int(it_e.get())
        except ValueError:
            return
        avg = draw_inflation(i_ax, i_fig, i_canvas, infl_data, yf, yt)
        if avg is not None:
            i_avg_lbl.config(text=f"Average: {avg:.2f}%  |  Range: {yf}–{yt}")
        i_canvas.draw()

    if_e, it_e, i_avg_lbl = ctrl_row(t2, '', ['1960', '2023'], 'Update Chart', update_infl)
    i_canvas = make_canvas(t2, i_fig)
    update_infl()


    # ════════════════════════════════════════════════════════════════════════════
    # TAB 3 — USD/INR HISTORY CHART
    # ════════════════════════════════════════════════════════════════════════════
    t3 = ttk.Frame(notebook, padding=0)
    notebook.add(t3, text='  USD/INR History  ')

    fx_fig = Figure(figsize=(9.4, 5.5), dpi=92)
    ax_top = fx_fig.add_subplot(211)
    ax_bot = fx_fig.add_subplot(212)

    def update_fx():
        try:
            yf = int(ff_e.get()); yt = int(ft_e.get())
        except ValueError:
            return
        res = draw_fx(ax_top, ax_bot, fx_fig, fx_canvas, fx_data, yf, yt)
        if res[0]:
            fx_avg_lbl.config(
                text=f"Avg Rate: INR {res[0]:.2f}  |  Avg YoY Change: {res[1]:+.2f}%  |  {yf}–{yt}")
        fx_canvas.draw()

    ff_e, ft_e, fx_avg_lbl = ctrl_row(t3, '', ['1960', '2024'], 'Update Chart', update_fx)
    fx_canvas = make_canvas(t3, fx_fig)
    update_fx()

    root.mainloop()

"""
Build:
pyinstaller uiInflate.py --add-data="inflation_rates.json:." \
    --add-data="usd_inr_rates.json:." --add-data="charts.py:."
"""