"""
Section 3.7.2 - Tableau de bord du cadre décisionnel (Streamlit)
  Page 1 : classement et carte des scores ou des classes, avec un seuil de condition minimale modifiable
  Page 2 : fiche explicative d'une province
  Page 3 : comparaison des deux secteurs
Fonctionne sans connexion Internet (utile pour la soutenance).
Il n'effectue aucun calcul TOPSIS : il lit les résultats produits par h_06 (scores, rangs et contributions).
Seuls des indicateurs agrégés par province sont affichés (licences ACLED et EDS).
Entrées : resultats/fiches_provinces_2024.xlsx et resultats/provinces_simplifiees.geojson
Lancement, dans le dossier des scripts :   streamlit run h_07_tableau_de_bord.py
Bibliothèques : pip install streamlit plotly pandas openpyxl
"""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.colors import sample_colorscale
import streamlit as st

ICI = Path(__file__).resolve().parent
RES = next((p for p in [ICI.parent / "resultats", ICI / "resultats", ICI] if (p / "fiches_provinces_2024.xlsx").exists()), None)
SECTEURS = {"agriculture": "Transformation du manioc", "transport": "Transport routier"}
CLASSES = ["Prioritaire", "À étudier", "Non prioritaire"]
COUL = {"Prioritaire": "#2E7D32", "À étudier": "#F9A825", "Non prioritaire": "#B0B0B0"}

st.set_page_config(page_title="Cadre décisionnel RDC", layout="wide")
if RES is None:
    st.error("Fichier fiches_provinces_2024.xlsx introuvable : lancez d'abord h_06_fiches_provinces.py.")
    st.stop()


@st.cache_data
def charger(version):
    f = RES / "fiches_provinces_2024.xlsx"
    synth = pd.read_excel(f, sheet_name="synthese", index_col="pcode")
    det = {s: pd.read_excel(f, sheet_name=f"detail_{s}", index_col="pcode") for s in SECTEURS}
    regles = pd.read_excel(f, sheet_name="regles")
    g = RES / "provinces_simplifiees.geojson"
    return synth, det, regles, json.loads(g.read_text(encoding="utf-8")) if g.exists() else None


synth, det, regles, geo = charger((RES / "fiches_provinces_2024.xlsx").stat().st_mtime)


def fr(x, d=2):
    return f"{x:,.{d}f}".replace(",", "\u00a0").replace(".", ",")


def classer(s, seuil, stabilite):
    """Condition minimale, seuils 0,50 et 0,25 (section 3.7.1), puis règle de stabilité (chapitre IV)."""
    ind = regles[regles.secteur == s].iloc[0]["indicateur"]
    val = det[s][det[s].code == ind]["valeur"].reindex(synth.index)
    C = synth[f"C_{s}"]
    score = np.select([C >= 0.50, C >= 0.25], CLASSES[:2], CLASSES[2])
    cl = pd.Series(np.where(val >= seuil, score, CLASSES[2]), index=synth.index)
    if stabilite:                                          # prioritaire, mais hors des 7 premières dans au moins un test
        cl = cl.mask((cl == CLASSES[0]) & (synth[f"pire_rang_{s}"] > 7), CLASSES[1])
    return val, cl


st.sidebar.title("Cadre décisionnel RDC")
page = st.sidebar.radio("Page", ["Classement et carte", "Fiche d'une province", "Comparer les secteurs"])
s = st.sidebar.selectbox("Projet", list(SECTEURS), format_func=SECTEURS.get)
regle = regles[regles.secteur == s].iloc[0]
defaut = float(regle["seuil_calcule"])
seuil = st.sidebar.number_input(f"Condition minimale : {regle['libelle'].lower()} ({regle['unite']})",
                                min_value=0.0, value=defaut, step=1.0, key=f"seuil_{s}",
                                help="Valeur par défaut : premier quartile (Q1). Remplacez-la par le besoin réel de votre projet.")
stab = st.sidebar.checkbox("Tenir compte des tests de sensibilité", value=True, key="stab",
                           help="Une province prioritaire qui sort des 7 premières places dans au moins un test passe « À étudier ».")
val, classe = classer(s, seuil, stab)
st.sidebar.caption("Ces deux réglages changent les classes, jamais les scores ni les rangs.")
st.sidebar.info("Données 2024. "
                "Le cadre présélectionne des provinces ; il ne calcule pas la rentabilité d'un projet.")

if page == "Classement et carte":
    st.title(f"Où investir ? {SECTEURS[s]}")
    for col, c in zip(st.columns(3), CLASSES):
        n = int((classe == c).sum())
        col.metric(c, f"{n} province{'s' if n > 1 else ''}")
    g, d = st.columns([1, 1.15])
    with g:
        vue = st.radio("Afficher sur la carte", ["Classe", "Score C"], horizontal=True)
        if geo is None:
            st.warning("Carte indisponible : placez le zip COD-AB dans le dossier des scripts et relancez h_06.")
        else:
            fig = go.Figure()
            for f in geo["features"]:                       # tracé direct : pas besoin d'Internet
                pc, geom = f["properties"]["pcode"], f["geometry"]
                polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
                xs, ys = [], []
                for poly in polys:
                    xs += [q[0] for q in poly[0]] + [None]
                    ys += [q[1] for q in poly[0]] + [None]
                r = synth.loc[pc]
                C = r[f"C_{s}"]
                coul = COUL[classe[pc]] if vue == "Classe" else sample_colorscale("YlGn", [C])[0]
                fig.add_trace(go.Scatter(x=xs, y=ys, fill="toself", mode="lines", fillcolor=coul, hoveron="fills",
                                         line=dict(color="white", width=1), showlegend=False, name="",
                                         text=f"{r['province']} : rang {r[f'rang_{s}']}, C = {fr(C, 3)}, {classe[pc].lower()}",
                                         hoverinfo="text"))
                fonce = (vue == "Classe" and classe[pc] == "Prioritaire") or (vue != "Classe" and C > 0.6)
                fig.add_annotation(x=f["properties"]["lon"], y=f["properties"]["lat"], text=str(r[f"rang_{s}"]), showarrow=False,
                                   font=dict(size=12, color="white" if fonce else "#222"))
            if vue == "Classe":
                for c in CLASSES:
                    fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", name=c, marker=dict(size=13, symbol="square", color=COUL[c])))
            else:
                fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", showlegend=False, marker=dict(
                    color=[0], colorscale="YlGn", cmin=0, cmax=1, showscale=True, colorbar=dict(title="C", len=0.5, thickness=14))))
            fig.update_xaxes(visible=False)
            fig.update_yaxes(visible=False, scaleanchor="x")
            fig.update_layout(height=560, margin=dict(l=0, r=0, t=0, b=0), plot_bgcolor="rgba(0,0,0,0)", separators=", ",
                              legend=dict(orientation="h", y=1.0, x=0))
            st.plotly_chart(fig)
    with d:
        t = pd.DataFrame({"Rang": synth[f"rang_{s}"], "Province": synth["province"], "Score C": synth[f"C_{s}"],
                          f"{regle['indicateur']} ({regle['unite']})": val, "Classe": classe,
                          "Risque": synth["niveau_risque"]}).sort_values("Rang")
        choix = st.multiselect("Filtrer par classe", CLASSES, default=CLASSES)
        t = t[t["Classe"].isin(choix)]
        sty = t.style.map(lambda c: f"color: {'#8A5A00' if c == 'À étudier' else '#5F5F5F' if c == 'Non prioritaire' else COUL[c]}; font-weight: 600",
                          subset=["Classe"]).format(precision=3, decimal=",", subset=["Score C"]).format(
                          precision=2, decimal=",", subset=[t.columns[3]])
        st.dataframe(sty, hide_index=True, height=560)

elif page == "Fiche d'une province":
    noms = synth["province"].sort_values()
    pc = st.selectbox("Province", noms.index, format_func=noms.get, index=list(noms).index("Kinshasa"))
    r = synth.loc[pc]
    st.title(r["province"])
    c = st.columns([1, 1, 1.7, 1])
    c[0].metric("Rang", f"{r[f'rang_{s}']} / 26")
    c[1].metric("Score C", fr(r[f"C_{s}"], 3))
    c[2].metric("Classe finale" if stab else "Classe provisoire", classe[pc])
    c[3].metric("Risque", r["niveau_risque"].capitalize())
    if val[pc] < seuil:
        st.warning(f"Condition minimale non remplie : {regle['libelle'].lower()} = {fr(val[pc])} {regle['unite']} "
                   f"(seuil : {fr(seuil)}).")
    st.caption(f"Rang selon les poids testés : de {int(r[f'meilleur_rang_{s}'])} à {int(r[f'pire_rang_{s}'])} (tests de sensibilité).")
    x = det[s].loc[pc].copy()
    x["nom"] = x["code"] + " " + x["indicateur"]
    g, d = st.columns(2)
    with g:
        st.subheader("Note par indicateur")
        fig = go.Figure(go.Bar(x=x["note"], y=x["nom"], orientation="h", marker_color="#1F5C99",
                               text=[fr(v) for v in x["note"]], textposition="outside", cliponaxis=False))
        fig.update_layout(height=440, margin=dict(l=0, r=30, t=5, b=0), separators=", ",
                          xaxis=dict(range=[0, 1.08], title="0 = moins favorable, 1 = plus favorable"), yaxis=dict(autorange="reversed"))
        st.plotly_chart(fig)
    with d:
        st.subheader("Pourquoi ce score ?")
        fig = go.Figure([go.Bar(x=x["atout_pct"], y=x["nom"], orientation="h", name="Atout (%)", marker_color="#2E7D32"),
                         go.Bar(x=-x["frein_pct"], y=x["nom"], orientation="h", name="Frein (%)", marker_color="#C2571A")])
        fig.update_layout(barmode="relative", height=440, margin=dict(l=0, r=10, t=5, b=0),
                          xaxis=dict(range=[-105, 105], tickvals=[-100, -50, 0, 50, 100], ticktext=["100", "50", "0", "50", "100"],
                                     title="Part de la distance (%)"),
                          yaxis=dict(autorange="reversed"), legend=dict(orientation="h", y=1.08))
        st.plotly_chart(fig)
    st.markdown(f"**Principaux atouts :** {r[f'atouts_{s}']}.  \n**Principaux freins :** {r[f'freins_{s}']}.")
    brut = f"{fr(r['K1'])} événement(s) pour 100 000 habitants, " if pd.notna(r["K1"]) else ""   # masqué dans la version en ligne
    st.markdown(f"**Violences :** {brut}sous-score {fr(r['sous_score_risque'])}.  \n"
                f"**Code des investissements (hors score) :** avantages pendant {r['N1_ans']} ans.")
    v = synth[synth["province"].isin(r["voisines"].split(", "))]
    st.subheader("Provinces voisines")
    st.dataframe(pd.DataFrame({"Province": v["province"], "Rang": v[f"rang_{s}"], "Classe": classe[v.index]}).sort_values("Rang"),
                 hide_index=True)

else:
    st.title("Dans quel secteur investir ?")
    st.caption("On compare les rangs, pas les scores : les deux scores ne reposent pas sur les mêmes indicateurs.")
    a, t = synth["rang_agriculture"], synth["rang_transport"]
    cl = {k: classer(k, float(st.session_state.get(f"seuil_{k}", regles[regles.secteur == k].iloc[0]["seuil_calcule"])), stab)[1]
          for k in SECTEURS}
    tab = pd.DataFrame({"Province": synth["province"], "Rang manioc": a, "Classe manioc": cl["agriculture"],
                        "Rang transport": t, "Classe transport": cl["transport"],
                        "Mieux placée en": np.select([a < t, t < a], ["manioc", "transport"], "égalité"),
                        "Écart de rang": (a - t).abs()})
    dbl = tab[(tab["Classe manioc"] == "Prioritaire") & (tab["Classe transport"] == "Prioritaire")]["Province"]
    st.success("Prioritaires dans les deux projets : " + (", ".join(dbl) or "aucune") + ".")
    st.dataframe(tab.sort_values("Rang manioc"), hide_index=True, height=640)

st.caption("Sources : ACLED (www.acleddata.com), EDS-RDC III, WorldPop, GHSL, VIIRS, SPAM 2020, CHIRPS, Malaria Atlas Project, "
           "contributeurs OpenStreetMap, Global Data Lab, COD-AB (OCHA). Calculs de l'auteur, données agrégées par province.")
