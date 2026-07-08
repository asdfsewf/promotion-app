import streamlit as st
import pandas as pd
from datetime import datetime

# 1. 파일 읽기 전용 함수
def load_data(file):
    if file.name.endswith('.csv'):
        try:
            file.seek(0)
            return pd.read_csv(file, encoding='cp949', sep=',')
        except:
            try:
                file.seek(0)
                return pd.read_csv(file, encoding='cp949', sep='\t')
            except:
                file.seek(0)
                return pd.read_csv(file, encoding='utf-8', sep=None, engine='python')
    else:
        file.seek(0)
        return pd.read_excel(file, engine='openpyxl')

# 2. 포상/자격 점수 사전
AWARD_MAP = {
    "훈장": 4.0, "포상": 4.0, "회계사": 4.0, "변호사": 4.0, "박사학위": 4.0,
    "대통령상": 3.0, "국무총리상": 2.5, "기사": 2.5, "MBA": 2.5,
    "도지사상": 2.0, "이사장상": 1.0, "기사2급": 1.0
}

st.set_page_config(page_title="승진 후보자 시스템", layout="wide")
st.title("🎖️ 전북테크노파크 승진 후보자 명부 산출 시스템")

# 파일 업로드
col1, col2 = st.columns(2)
with col1:
    master_file = st.file_uploader("1. 인사기록_마스터 (엑셀/CSV)", type=["csv", "xlsx"])
with col2:
    perf_files = st.file_uploader("2. 근평_원본_파일들 (2023, 2024, 2025 등)", type=["csv", "xlsx"], accept_multiple_files=True)

if master_file:
    df_m = load_data(master_file)
    df_m.columns = df_m.columns.str.strip()
    
    if '현직급임용일' not in df_m.columns:
        st.error(f"파일 안에 '현직급임용일' 컬럼이 없습니다. 현재 컬럼들: {df_m.columns.tolist()}")
    else:
        now = datetime.now()
        df_m['임용일_dt'] = pd.to_datetime(df_m['현직급임용일'])
        df_m['재직년수'] = (now - df_m['임용일_dt']).dt.days / 365.25
        
        min_years = {'1급':5, '2급':5, '3급':4, '4급':4, '5급':3, '6급':2}
        
        def check_eligible(row):
            징계 = str(row.get('징계처분유무', ''))
            상태 = str(row.get('상태', ''))
            직위해제 = str(row.get('직위해제유무', ''))
            if 징계 == '유' or 상태 != '재직' or 직위해제 == '유': return False
            return row['재직년수'] >= min_years.get(row['직급'], 0)

        final_df = df_m[df_m.apply(check_eligible, axis=1)].copy()

        if perf_files:
            for f in perf_files:
                perf_df = load_data(f)
                perf_df.columns = perf_df.columns.str.strip()
                year = f.name[:4]
                if '점수' in perf_df.columns:
                    perf_df.rename(columns={'점수': f'점수_{year}'}, inplace=True)
                    final_df = pd.merge(final_df, perf_df[['사번', f'점수_{year}']], on='사번', how='left')
                    final_df[f'점수_{year}'] = final_df[f'점수_{year}'].fillna(0)
            
            # [점수 연산]
            def calc_score(row):
                s25 = row.get('점수_2025', 0)
                s24 = row.get('점수_2024', 0)
                s23 = row.get('점수_2023', 0)
                if row['직급'] in ['1급', '2급', '3급']:
                    perf_100 = (s25*0.5 + s24*0.3 + s23*0.2)
                else:
                    perf_100 = (s25*0.6 + s24*0.4)
                perf_score = round(perf_100 * 0.70, 2)
                months_worked = (now.year - row['임용일_dt'].year) * 12 + (now.month - row['임용일_dt'].month)
                req_m = min_years.get(row['직급'], 0) * 12
                career_score = min(26.0, 20.0 + (max(0, months_worked - req_m) * 0.1))
                award_val = AWARD_MAP.get(str(row.get('보유포상', '')), 0)
                cert_val = AWARD_MAP.get(str(row.get('보유자격', '')), 0)
                award_score = min(4.0, max(award_val, cert_val))
                return perf_score + career_score + award_score

            final_df['총점'] = final_df.apply(calc_score, axis=1)
            
            # 1. 정렬: 직급 + 총점
            final_df = final_df.sort_values(by=['직급', '총점'], ascending=[True, False])
            
            # 2. 직급별 순위 계산 (groupby)
            final_df['순위'] = final_df.groupby('직급')['총점'].rank(method='min', ascending=False).astype(int)
            
            # 3. 전체 데이터 순서 정리 (순위가 맨 앞)
            cols = ['순위'] + [col for col in final_df.columns if col != '순위']
            final_df = final_df[cols]
            
            # 4. 직급별 출력
            unique_grades = final_df['직급'].unique()
            for grade in unique_grades:
                st.divider()
                st.subheader(f"🎖️ {grade} 승진 후보자 명단")
                # 해당 직급 명단에서 '직급' 컬럼만 제외하고 출력
                grade_df = final_df[final_df['직급'] == grade].drop(columns=['직급'])
                st.dataframe(grade_df, use_container_width=True, hide_index=True)
            
            st.divider()
            csv = final_df.to_csv(index=False).encode('utf-8-sig')
            st.download_button("📂 전체 승진후보자 명부 다운로드 (CSV)", csv, "승진명부_전체.csv")