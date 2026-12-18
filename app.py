import streamlit as st
import pandas as pd
import numpy as np
from PIL import Image
from deepface import DeepFace
from supabase import create_client
from datetime import datetime
from zoneinfo import ZoneInfo
import io

# Configuração da página
st.set_page_config(page_title="Ponto Eletrônico", page_icon="🕒", layout="centered")

# Conexão com o Supabase via Secrets
@st.cache_resource
def iniciar_supabase():
    url = st.secrets["SUPABASE_URL"]
    key = st.secrets["SUPABASE_KEY"]
    return create_client(url, key)

supabase = iniciar_supabase()

# Funções de Inteligência Facial (Apenas Vetor)
# Funções de Inteligência Facial (Apenas Vetor)
def extrair_vetor(imagem_bytes):
    img = Image.open(imagem_bytes).convert("RGB")
    img_np = np.array(img)
    resultado = DeepFace.represent(
        img_path=img_np,
        model_name="Facenet",
        enforce_detection=True,
        detector_backend="ssd"
    )
    return resultado[0]["embedding"]


def comparar_vetores(vetor1, vetor2, limite=0.40):
    v1 = np.array(vetor1)
    v2 = np.array(vetor2)
    distancia = 1 - (np.dot(v1, v2) / (np.linalg.norm(v1) * np.linalg.norm(v2)))
    return distancia <= limite

def hora_atual_br():
    return datetime.now(ZoneInfo("America/Sao_Paulo"))

# Interface Principal
st.title("🕒 Ponto Eletrônico")
aba = st.sidebar.radio("Menu", ["Registrar Ponto", "Cadastrar Funcionário", "Exportar Excel"])

# --- ABA 1: REGISTRAR PONTO ---
if aba == "Registrar Ponto":
    st.subheader("Validação Facial + PIN")
    pin = st.text_input("Digite seu PIN (4 números):", type="password", max_chars=4)
    tipo = st.selectbox("Tipo de Registro:", ["Entrada", "Saída Almoço", "Volta Almoço", "Saída"])
    foto = st.camera_input("Olhe para a câmera e tire a foto")

    if st.button("Confirmar Ponto", type="primary", use_container_width=True):
        if not pin or len(pin) != 4 or not foto:
            st.error("Digite seu PIN de 4 números e capture a foto.")
        else:
            with st.spinner("Validando identidade..."):
                res = supabase.table("funcionarios").select("*").eq("pin", pin).execute()
                if not res.data:
                    st.error("PIN não encontrado.")
                else:
                    func = res.data[0]
                    try:
                        vetor_atual = extrair_vetor(foto)
                        if comparar_vetores(func["vetor_facial"], vetor_atual):
                            agora = hora_atual_br()
                            supabase.table("registros_ponto").insert({
                                "data": agora.strftime("%d/%m/%Y"),
                                "hora": agora.strftime("%H:%M:%S"),
                                "nome": func["nome"],
                                "cargo": func["cargo"],
                                "tipo": tipo
                            }).execute()
                            st.success(f"✅ Ponto registrado: **{func['nome']}** ({tipo}) às {agora.strftime('%H:%M')}")
                        else:
                            st.error("❌ Rosto não confere com o PIN informado.")
                    except Exception:
                        st.error("Não foi possível detectar um rosto nítido. Tente novamente com boa luz.")

# --- ABA 2: CADASTRAR FUNCIONÁRIO ---
elif aba == "Cadastrar Funcionário":
    st.subheader("Novo Cadastro (Máx. 50 funcionários)")
    res_total = supabase.table("funcionarios").select("id", count="exact").execute()
    total = res_total.count or 0

    if total >= 50:
        st.warning("Limite de 50 funcionários atingido.")
    else:
        st.caption(f"Cadastrados atualmente: {total} / 50")
        with st.form("cadastro_form"):
            nome = st.text_input("Nome Completo")
            cargo = st.text_input("Cargo / Função")
            pin = st.text_input("Crie um PIN de 4 números", max_chars=4)
            foto_cad = st.camera_input("Tire uma foto nítida do rosto")
            enviar = st.form_submit_button("Salvar Cadastro")

            if enviar:
                if not nome or not pin or len(pin) != 4 or not pin.isdigit() or not foto_cad:
                    st.error("Preencha todos os campos (PIN com 4 números) e tire a foto.")
                else:
                    with st.spinner("Processando vetor facial..."):
                        try:
                            vetor = extrair_vetor(foto_cad)
                            supabase.table("funcionarios").insert({
                                "nome": nome.strip(),
                                "cargo": cargo.strip(),
                                "pin": pin,
                                "vetor_facial": vetor
                            }).execute()
                            st.success(f"Funcionário **{nome}** cadastrado com sucesso!")
                        except Exception as e:
                         if "duplicate key" in str(e).lower():
                             st.error("Este PIN já está sendo usado por outro funcionário.")
                         elif "face could not be detected" in str(e).lower():
                             st.error("Rosto não detectado. Aproxime-se mais da câmera e melhore a luz.")
                         else:
                             st.error(f"Erro técnico: {e}")


# --- ABA 3: EXPORTAR EXCEL ---
elif aba == "Exportar Excel":
    st.subheader("Relatório de Frequência")
    res = supabase.table("registros_ponto").select("data, hora, nome, cargo, tipo").order("id", desc=True).execute()
    
    if res.data:
        df = pd.DataFrame(res.data)
        df.columns = ["Data", "Hora", "Nome", "Cargo", "Tipo"]
        st.dataframe(df, use_container_width=True)

        buffer = io.BytesIO()
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="Ponto")
        
        st.download_button(
            label="📥 Baixar Planilha Excel (.xlsx)",
            data=buffer.getvalue(),
            file_name=f"Ponto_Eletronico_{hora_atual_br().strftime('%Y_%m')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True
        )
    else:
        st.info("Nenhum ponto registrado ainda.")
