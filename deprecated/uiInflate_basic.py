"""uiInflate_basic.py — Comprehensive Inflation & FX Dashboard (3 tabs, scrollable)."""
import tkinter as tk
from tkinter import ttk, messagebox
import json, sys, os
from inflation import convert_price_based_on_inflation
from basket import basket_comparison

if hasattr(sys, '_MEIPASS'):
    BASE_DIR = sys._MEIPASS
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

def load_json(f):
    with open(os.path.join(BASE_DIR, f), 'r', encoding='utf-8') as fp:
        return json.load(fp)

fx_raw  = load_json('usd_inr_rates.json')
fx_data = {e['Year']: e for e in fx_raw['data']}
FX_YRS  = [str(y) for y in sorted(fx_data.keys())]

# ── palette ───────────────────────────────────────────────────────────────────
BG, CARD, BORDER = '#f1f5f9', '#ffffff', '#cbd5e1'
ACCENT, RED, GREEN, GREY = '#2563eb', '#dc2626', '#16a34a', '#64748b'
SUBTEXT, RES = '#64748b', '#eff6ff'
HDR_BG = '#1e3a5f'

# ── root ──────────────────────────────────────────────────────────────────────
root = tk.Tk()
root.title("Inflation & FX Purchasing Power Dashboard")
root.geometry("700x680")
root.minsize(600, 540)
root.configure(bg=BG)

sty = ttk.Style(); sty.theme_use('clam')
sty.configure('.',             background=BG, foreground='#0f172a', font=('Helvetica', 10))
sty.configure('TFrame',        background=BG)
sty.configure('TLabel',        background=BG)
sty.configure('TRadiobutton',  background=BG)
sty.configure('TNotebook',     background=BG, borderwidth=0)
sty.configure('TNotebook.Tab', font=('Helvetica', 10, 'bold'), padding=[14, 6])
sty.configure('TButton',       font=('Helvetica', 10, 'bold'), padding=6)

nb = ttk.Notebook(root)
nb.pack(fill='both', expand=True, padx=10, pady=10)

# ── helpers ───────────────────────────────────────────────────────────────────
def scrollable(parent):
    """Embed scrollable inner frame; return inner frame."""
    c  = tk.Canvas(parent, bg=BG, highlightthickness=0)
    sb = ttk.Scrollbar(parent, orient='vertical', command=c.yview)
    inn = tk.Frame(c, bg=BG)
    win = c.create_window((0,0), window=inn, anchor='nw')
    inn.bind('<Configure>', lambda e: c.configure(scrollregion=c.bbox('all')))
    c.bind('<Configure>', lambda e: c.itemconfig(win, width=e.width))
    c.configure(yscrollcommand=sb.set)
    c.pack(side='left', fill='both', expand=True)
    sb.pack(side='right', fill='y')
    c.bind_all('<MouseWheel>', lambda e: c.yview_scroll(int(-e.delta/120), 'units'))
    return inn

def inp_frame(parent):
    f = tk.Frame(parent, bg=BG); f.pack(fill='x', padx=14, pady=(14,8))
    return f

def field(parent, lbl, default, width=12):
    f = tk.Frame(parent, bg=BG); f.pack(side='left', padx=8)
    tk.Label(f, text=lbl, font=('Helvetica', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(anchor='w')
    e = ttk.Entry(f, width=width); e.pack(); e.insert(0, default)
    return e

def section(parent, title):
    tk.Label(parent, text=title, font=('Helvetica', 9, 'bold'),
             fg=SUBTEXT, bg=BG).pack(anchor='w', padx=10, pady=(10, 2))

def card(parent, pady=4):
    o = tk.Frame(parent, bg=BORDER, padx=1, pady=1)
    o.pack(fill='x', padx=10, pady=pady)
    i = tk.Frame(o, bg=CARD, padx=14, pady=10)
    i.pack(fill='both', expand=True)
    return i

def lbl(parent, text, font=None, fg=None, anchor='w', wrap=0):
    kw = dict(text=text, font=font or ('Helvetica', 10),
              fg=fg or '#0f172a', bg=CARD, anchor=anchor)
    if wrap: kw['wraplength'] = wrap
    w = tk.Label(parent, **kw); w.pack(fill='x', pady=1)
    return w

def sep(parent):
    tk.Frame(parent, bg=BORDER, height=1).pack(fill='x', pady=5)

def big(parent, text='', fg=ACCENT):
    w = tk.Label(parent, text=text, font=('Helvetica', 18, 'bold'), fg=fg, bg=CARD)
    w.pack(pady=(2,4))
    return w

def table_header(parent, cols, widths):
    h = tk.Frame(parent, bg=HDR_BG)
    h.pack(fill='x')
    for txt, w in zip(cols, widths):
        tk.Label(h, text=txt, font=('Helvetica', 8, 'bold'),
                 fg='white', bg=HDR_BG, width=w, anchor='center').pack(side='left', padx=2, pady=4)

def table_row(parent, vals, widths, colors=None, bg=CARD):
    f = tk.Frame(parent, bg=bg)
    f.pack(fill='x')
    for i, (val, w) in enumerate(zip(vals, widths)):
        fg = (colors[i] if colors else None) or '#0f172a'
        tk.Label(f, text=val, font=('Helvetica', 9), fg=fg, bg=bg,
                 width=w, anchor='center').pack(side='left', padx=2, pady=3)


# ══════════════════════════════════════════════════════════════════════════════
# TAB 1 — INFLATION
# ══════════════════════════════════════════════════════════════════════════════
t1      = ttk.Frame(nb); nb.add(t1, text='  Inflation  ')
t1_inp  = inp_frame(t1)
e_amt   = field(t1_inp, "Amount (INR)", "10000", 14)
e_sy    = field(t1_inp, "From Year",    "2000",   8)
e_ey    = field(t1_inp, "To Year",      "2024",   8)
bf1     = tk.Frame(t1_inp, bg=BG); bf1.pack(side='left', padx=12)
tk.Label(bf1, bg=BG).pack()
ttk.Button(bf1, text="Calculate", command=lambda: do_inflation(), width=14).pack()
ttk.Separator(t1, orient='horizontal').pack(fill='x', padx=10, pady=4)
t1_sc   = scrollable(t1)

# placeholders – rebuilt on each calculate
t1_results_frame = [None]

def do_inflation():
    try:
        amt = float(e_amt.get()); sy = int(e_sy.get()); ey = int(e_ey.get())
    except ValueError:
        messagebox.showerror("Error", "Enter valid numbers."); return
    if sy >= ey:
        messagebox.showerror("Error", "To Year must be > From Year."); return

    # clear previous
    for w in t1_sc.winfo_children(): w.destroy()

    result    = convert_price_based_on_inflation(amt, sy, ey)
    factor    = round(result / amt, 3)
    worth_now = round(amt / factor, 2)   # real purchasing value today
    depr_pct  = round((worth_now - amt) / amt * 100, 2)
    infl_pct  = round((result - amt) / amt * 100, 2)

    # ── Summary ──
    section(t1_sc, "INFLATION SUMMARY")
    c = card(t1_sc)
    lbl(c, f"INR {amt:,.2f} in {sy}  (original)  ──►  Real worth: INR {worth_now:,.2f} by {ey} \u2193",
        font=('Helvetica', 11, 'bold'), fg=RED)
    sep(c)
    lbl(c, f"Inflation Factor       :  {factor}×")
    lbl(c, f"Total Inflation        :  +{infl_pct:.2f}%  over {ey-sy} years")
    lbl(c, f"Avg Annual Inflation   :  ~{round(infl_pct/(ey-sy),2):.2f}% / year")

    # ── Purchasing power erosion ──
    section(t1_sc, "PURCHASING POWER EROSION")
    c2 = card(t1_sc)
    big(c2, f"{depr_pct:.2f}%", fg=RED)
    lbl(c2, f"← Purchasing power LOST in cash  |  Inflation: {factor}×", fg=RED, font=('Helvetica', 10, 'bold'))
    sep(c2)
    lbl(c2, f"Original Cash Amount   :  INR {amt:,.2f} in {sy}")
    lbl(c2, f"Real worth in {ey}      :  INR {worth_now:,.2f}")
    lbl(c2, f"Target Cash Needed     :  INR {result:,.2f} (to match same buying power)")
    lbl(c2, f"₹1 in {sy} has depreciated to ₹{round(1/factor,3)} in real value by {ey}", fg=GREY)

    # ── Basket table ──
    section(t1_sc, f"ITEM PRICE COMPARISON  ({sy}  →  {ey})  — Authentic Price & Cash Depreciation")
    c3 = card(t1_sc)
    COLS   = ["Item", f"Price {sy}", f"Price {ey}", "Item Infl. %", "Cash Depr. %"]
    WIDTHS = [24, 12, 12, 12, 12]
    table_header(c3, COLS, WIDTHS)
    rows = basket_comparison(sy, ey)
    for i, r in enumerate(rows):
        bg_r      = '#f8fafc' if i % 2 == 0 else CARD
        pf        = r['price_from']
        pt        = r['price_to']
        item_infl = r['change_pct']
        cash_depr = round((pf - pt) / pt * 100, 2) if pt else 0
        
        pf_str = f"₹{pf:,.2f}" if pf < 1000 else f"₹{pf:,.0f}"
        pt_str = f"₹{pt:,.2f}" if pt < 1000 else f"₹{pt:,.0f}"
        infl_str = f"{item_infl:+.1f}%"
        depr_str = f"{cash_depr:.1f}%"
        
        table_row(c3,
                  [f"{r['icon']} {r['label']}", pf_str, pt_str, infl_str, depr_str],
                  WIDTHS,
                  colors=[None, None, None, RED, RED],
                  bg=bg_r)
    tk.Label(c3, text="* Actual prices are compiled averages from historical market data in India.",
             font=('Helvetica', 7), fg=GREY, bg=CARD).pack(anchor='w', pady=(6,0))


# ══════════════════════════════════════════════════════════════════════════════
# TAB 2 — USD/INR
# ══════════════════════════════════════════════════════════════════════════════
t2     = ttk.Frame(nb); nb.add(t2, text='  USD / INR  ')
t2_inp = inp_frame(t2)

e_uamt  = field(t2_inp, "Amount",    "100",  10)
fx_dir  = tk.StringVar(value='USD_TO_INR')
df2     = tk.Frame(t2_inp, bg=BG); df2.pack(side='left', padx=6)
tk.Label(df2, text="Direction", font=('Helvetica', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(anchor='w')
ttk.Radiobutton(df2, text="USD→INR", variable=fx_dir, value='USD_TO_INR').pack(anchor='w')
ttk.Radiobutton(df2, text="INR→USD", variable=fx_dir, value='INR_TO_USD').pack(anchor='w')

e_ufrom = field(t2_inp, "From Year", "2000", 8)
e_uto   = field(t2_inp, "To Year",   "2024", 8)

# combobox year selectors
def _make_combo(parent, lbl_text, default):
    f = tk.Frame(parent, bg=BG); f.pack(side='left', padx=6)
    tk.Label(f, text=lbl_text, font=('Helvetica', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(anchor='w')
    cb = ttk.Combobox(f, values=FX_YRS, state='readonly', width=8); cb.pack(); cb.set(default)
    return cb

# Replace plain entry for years with comboboxes
for w in list(t2_inp.winfo_children())[-2:]: w.destroy()
cb_from = _make_combo(t2_inp, "From Year", "2000")
cb_to   = _make_combo(t2_inp, "To Year",   "2024")

# ── API Background Sync ───────────────────────────────────────────────────────
from api_sync import start_background_sync

def reload_ui_data():
    global fx_data, FX_YRS
    try:
        fx_raw  = load_json('usd_inr_rates.json')
        fx_data = {e['Year']: e for e in fx_raw['data']}
        FX_YRS  = [str(y) for y in sorted(fx_data.keys())]
        cb_from.config(values=FX_YRS)
        cb_to.config(values=FX_YRS)
        print("Basic dashboard successfully refreshed with newly synced REST API data.")
    except Exception as e:
        print(f"Error reloading synced data: {e}")

start_background_sync(BASE_DIR, reload_ui_data)

bf2 = tk.Frame(t2_inp, bg=BG); bf2.pack(side='left', padx=12)
tk.Label(bf2, bg=BG).pack()
ttk.Button(bf2, text="Calculate", command=lambda: do_fx(), width=14).pack()
ttk.Separator(t2, orient='horizontal').pack(fill='x', padx=10, pady=4)
t2_sc = scrollable(t2)

def do_fx():
    try:    amt = float(e_uamt.get())
    except: messagebox.showerror("Error", "Enter a valid amount."); return
    try:    yf  = int(cb_from.get()); yt = int(cb_to.get())
    except: messagebox.showerror("Error", "Select valid years."); return
    if yf == yt:
        messagebox.showerror("Error", "From and To years must differ."); return

    df = fx_data.get(yf); dt = fx_data.get(yt)
    if not df or not dt:
        messagebox.showerror("Error", "No FX data for selected years."); return

    for w in t2_sc.winfo_children(): w.destroy()

    rf, rt    = df['Rate'], dt['Rate']
    rd        = round(rt - rf, 2)
    rp        = round(rd / rf * 100, 2)
    is_depre  = rd > 0
    trend_txt = "INR Depreciation (INR weakened vs USD)" if is_depre else "INR Appreciation (INR strengthened vs USD)"
    tc        = RED if is_depre else GREEN
    arrow     = "↓" if is_depre else "↑"
    usd2inr   = (fx_dir.get() == 'USD_TO_INR')

    if usd2inr:
        cv_from = round(amt * rf, 2); cv_to = round(amt * rt, 2)
        cv_d    = round(cv_to - cv_from, 2)
        cv_lf   = f"USD {amt:,.2f} in {yf}  =  INR {cv_from:,.2f}"
        cv_lt   = f"USD {amt:,.2f} in {yt}  =  INR {cv_to:,.2f}"
        cv_sym  = "INR"
    else:
        cv_from = round(amt / rf, 4); cv_to = round(amt / rt, 4)
        cv_d    = round(cv_to - cv_from, 4)
        cv_lf   = f"INR {amt:,.2f} in {yf}  =  USD {cv_from:,.4f}"
        cv_lt   = f"INR {amt:,.2f} in {yt}  =  USD {cv_to:,.4f}"
        cv_sym  = "USD"
    cv_p = round(cv_d / cv_from * 100, 2) if cv_from else 0
    cv_c = (RED if cv_d > 0 else GREEN) if usd2inr else (GREEN if cv_d > 0 else RED)

    # ── Exchange Rate ──
    section(t2_sc, "EXCHANGE RATE")
    c = card(t2_sc)
    lbl(c, f"{yf}  :  1 USD  =  INR {rf:.2f}")
    lbl(c, f"{yt}  :  1 USD  =  INR {rt:.2f}", font=('Helvetica', 10, 'bold'))
    sep(c)
    lbl(c, f"{arrow}  Rate Change  :  INR {rd:+.2f} per USD", fg=tc,
        font=('Helvetica', 11, 'bold'))
    lbl(c, f"Percentage Change  :  {rp:+.2f}%", fg=tc)
    lbl(c, f"Trend  :  {trend_txt}", fg=tc)

    # ── Converted Amount ──
    section(t2_sc, "CONVERTED AMOUNT")
    c2 = card(t2_sc)
    lbl(c2, cv_lf)
    lbl(c2, cv_lt, font=('Helvetica', 10, 'bold'))
    sep(c2)
    lbl(c2, f"{arrow}  Difference  :  {cv_sym} {cv_d:+,.2f}", fg=cv_c,
        font=('Helvetica', 11, 'bold'))
    lbl(c2, f"Percentage Change  :  {cv_p:+.2f}%", fg=cv_c)

    # ── INR Value Analysis ──
    section(t2_sc, "INR VALUE ANALYSIS")
    c3 = card(t2_sc)
    inr_from = round(amt * rf, 2) if usd2inr else amt
    inr_to   = round(amt * rt, 2) if usd2inr else amt
    need_more = round(inr_to - inr_from, 2)
    real_loss = round((rt - rf) / rf * 100, 2)
    lbl(c3, f"To buy the same USD value in {yt}, you need:")
    lbl(c3, f"INR {inr_to:,.2f}  (was INR {inr_from:,.2f} in {yf})",
        font=('Helvetica', 11, 'bold'), fg=tc)
    lbl(c3, f"Extra INR needed  :  ₹{need_more:+,.2f}  ({real_loss:+.2f}%)", fg=tc)
    sep(c3)
    lbl(c3, f"In {yf}, INR 1 = USD {round(1/rf,4)}")
    lbl(c3, f"In {yt}, INR 1 = USD {round(1/rt,4)}",
        fg=RED if is_depre else GREEN)
    loss_per_rupee = round((1/rt - 1/rf) / (1/rf) * 100, 2)
    lbl(c3, f"Each Rupee is now worth  {loss_per_rupee:.2f}%  "
            f"{'less' if is_depre else 'more'}  in USD terms",
        fg=tc, font=('Helvetica', 10, 'bold'))


# ══════════════════════════════════════════════════════════════════════════════
# TAB 3 — COMBINED ANALYSIS
# ══════════════════════════════════════════════════════════════════════════════
t3     = ttk.Frame(nb); nb.add(t3, text='  Combined Analysis  ')
t3_inp = inp_frame(t3)
e_camt  = field(t3_inp, "Amount (INR)", "10000", 14)
e_csy   = field(t3_inp, "From Year",    "2000",   8)
e_cey   = field(t3_inp, "To Year",      "2024",   8)
bf3 = tk.Frame(t3_inp, bg=BG); bf3.pack(side='left', padx=12)
tk.Label(bf3, bg=BG).pack()
ttk.Button(bf3, text="Calculate", command=lambda: do_combined(), width=16).pack()
ttk.Separator(t3, orient='horizontal').pack(fill='x', padx=10, pady=4)
t3_sc = scrollable(t3)

def do_combined():
    try:
        amt = float(e_camt.get()); sy = int(e_csy.get()); ey = int(e_cey.get())
    except ValueError:
        messagebox.showerror("Error", "Enter valid numbers."); return
    if sy >= ey:
        messagebox.showerror("Error", "To Year must be > From Year."); return

    for w in t3_sc.winfo_children(): w.destroy()

    df = fx_data.get(sy); dt = fx_data.get(ey)
    if not df or not dt:
        messagebox.showerror("Error", "No FX data for selected years."); return

    inflated   = convert_price_based_on_inflation(amt, sy, ey)
    factor     = round(inflated / amt, 3)
    real_worth = round(amt / factor, 2)
    depr_pct   = round((real_worth - amt) / amt * 100, 2)
    infl_pct   = round((inflated - amt) / amt * 100, 2)

    rf, rt   = df['Rate'], dt['Rate']
    rd       = round(rt - rf, 2)
    fx_pct   = round(rd / rf * 100, 2)
    is_depre = rd > 0

    # USD equivalents
    usd_orig       = round(amt / rf, 2)
    usd_real       = round(real_worth / rt, 2)
    usd_held_nom   = round(amt / rt, 2)
    comb_loss      = round((usd_real - usd_orig) / usd_orig * 100, 2)
    usd_in_inr_now = round(usd_orig * rt, 2)
    usd_advantage  = round(usd_in_inr_now / real_worth, 2)

    # Dual erosion percentages
    real_loss_inr  = depr_pct
    
    tc = RED if is_depre else GREEN

    # ── Overview ──
    section(t3_sc, "COMBINED OVERVIEW")
    c = card(t3_sc)
    lbl(c, f"Starting Amount    :  INR {amt:,.2f}  ({sy})", font=('Helvetica', 10))
    lbl(c, f"Real worth today   :  INR {real_worth:,.2f}  ({ey}) \u2193",
        font=('Helvetica', 11, 'bold'), fg=RED)
    sep(c)
    lbl(c, f"Inflation factor   :  {factor}×  (Nominal equivalent: INR {inflated:,.2f})")
    lbl(c, f"USD / INR exchange :  1 USD = {rf:.2f} ({sy}) ──► {rt:.2f} ({ey})  [{fx_pct:+.2f}%]")

    # ── Dual Erosion ──
    section(t3_sc, "DUAL EROSION — INFLATION + FX")
    c2 = card(t3_sc)
    lbl(c2, f"USD {usd_orig:,.2f}  ← value of INR {amt:,.0f} in {sy} (original)")
    lbl(c2, f"USD {usd_real:,.2f}  ← real USD worth today if kept as INR cash (A)", fg=RED)
    lbl(c2, f"USD {usd_orig:,.2f}  ← USD value today if kept as USD cash (B)", fg=GREEN)
    sep(c2)
    lbl(c2, f"Domestic Purchasing Power LOST (held INR) :  {real_loss_inr:.2f}%", fg=RED,
        font=('Helvetica', 10, 'bold'))
    lbl(c2, f"Combined Real USD Value LOST (held INR)    :  {comb_loss:.2f}%", fg=RED,
        font=('Helvetica', 10, 'bold'))
    lbl(c2,
        f"If kept as INR: purchasing power erodes to INR {real_worth:,.2f} (≈ USD {usd_real:,.2f}).\n"
        f"If kept as USD: USD {usd_orig:,.2f} held converts to INR {usd_in_inr_now:,.2f} today.\n"
        f"Holding USD protects value, giving {usd_advantage}× more real purchasing power in {ey}.",
        fg=GREY, wrap=560)

    # ── Basket comparison (INR + USD) ──
    section(t3_sc, f"PURCHASING POWER COMPARISON — ITEMS  ({sy}  →  {ey})")
    c3 = card(t3_sc)
    COLS   = ["Item", f"Price {sy}", f"Price {ey}", "INR Held (Buys %)", "USD Held (Buys %)", "USD Benefit"]
    WIDTHS = [20, 10, 10, 14, 14, 9]
    table_header(c3, COLS, WIDTHS)
    rows = basket_comparison(sy, ey)
    for i, r in enumerate(rows):
        bg_r         = '#f8fafc' if i % 2 == 0 else CARD
        pf           = r['price_from']
        pt           = r['price_to']
        
        # Percentage of item you can buy today if you held pf INR
        inr_buys_pct = (pf / pt * 100) if pt else 0
        
        # INR value today if you converted pf to USD in sy and held it
        usd_held_val = (pf / rf * rt) if (rf and rt) else pf
        # Percentage of item you can buy today if you held that USD
        usd_buys_pct = (usd_held_val / pt * 100) if pt else 0
        
        # Benefit multiplier of holding USD vs INR
        usd_benefit  = (rt / rf) if (rf and rt) else 1.0
        
        pf_str       = f"₹{pf:,.2f}" if pf < 1000 else f"₹{pf:,.0f}"
        pt_str       = f"₹{pt:,.2f}" if pt < 1000 else f"₹{pt:,.0f}"
        
        inr_held_str = f"₹{pf:,.0f} ({inr_buys_pct:.1f}%)" if pf >= 1000 else f"₹{pf:,.2f} ({inr_buys_pct:.1f}%)"
        usd_held_str = f"₹{usd_held_val:,.0f} ({usd_buys_pct:.1f}%)" if usd_held_val >= 1000 else f"₹{usd_held_val:,.2f} ({usd_buys_pct:.1f}%)"
        
        benefit_str  = f"{usd_benefit:.2f}x"
        col          = GREEN if usd_benefit > 1.0 else TEXT
        
        table_row(c3,
                  [f"{r['icon']} {r['label']}", pf_str, pt_str, inr_held_str, usd_held_str, benefit_str],
                  WIDTHS,
                  colors=[None, None, None, RED, GREEN, col],
                  bg=bg_r)
    tk.Label(c3,
             text="* Buys % shows how much of the item you can buy today using cash held from the base year. USD Benefit shows the purchasing power multiplier of holding USD instead of INR.",
             font=('Helvetica', 7), fg=GREY, bg=CARD).pack(anchor='w', pady=(6,0))

root.mainloop()
