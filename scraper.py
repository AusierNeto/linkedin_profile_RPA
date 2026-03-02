import os
import time
import pandas as pd
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

# Carrega as variáveis de ambiente (Login e Senha)
load_dotenv()

# Configurações de Login
LINKEDIN_EMAIL = os.getenv("LINKEDIN_EMAIL")
LINKEDIN_PASSWORD = os.getenv("LINKEDIN_PASSWORD")

if not LINKEDIN_EMAIL or not LINKEDIN_PASSWORD:
    raise ValueError("Por favor, configure LINKEDIN_EMAIL e LINKEDIN_PASSWORD no arquivo .env.")

# Lista de perfis para pesquisar (você pode carregar de um CSV, etc.)
PROFILES_TO_SEARCH = [
    "Pedro Ivo P Lancellotta"
]

def login_to_linkedin(page):
    """Realiza o login no LinkedIn."""
    print("Navegando para o LinkedIn...")
    page.goto("https://www.linkedin.com/login")
    
    # Campo de e-mail e senha
    page.fill("#username", LINKEDIN_EMAIL)
    page.fill("#password", LINKEDIN_PASSWORD)
    
    # Botão de entrar
    print("Efetuando login...")
    page.click("button[type='submit']")
    
    # Aguarda o feed do LinkedIn carregar (indicativo de login com sucesso)
    # Aguarda o feed do LinkedIn carregar ou uma possível verificação de segurança
    print("Aguardando carregamento da página principal ou verificação de segurança...")
    try:
        # Espera que a URL mude para o feed ou que um elemento chave apareça
        page.wait_for_url("https://www.linkedin.com/feed/**", timeout=15000)
        print("Login bem-sucedido. URL mudou para o Feed.")
    except Exception:
        print("Aviso: A URL do feed não foi alcançada rapidamente.")
        print("Verifique no navegador se o LinkedIn pedindo PIN, CAPTCHA ou se a página está lenta.")
        print("Aguardando mais 90 segundos...")
        try:
            # Alternativa: Espera o badge de notificação ou o avatar de perfil
            page.wait_for_selector(".global-nav__me-photo", timeout=90000)
            print("Login confirmado após verificação ou carregamento lento (Foto de perfil encontrada).")
        except Exception:
            print("Aviso crítico: Não foi possível detectar o login após 90 segundos. O script vai tentar rodar de qualquer forma.")

def search_profile(page, profile_name):
    """Pesquisa e navega para o perfil usando a busca gradativa nas sugestões."""
    print(f"\nBuscando pelo perfil: {profile_name}")
    
    # Aguarda a barra de pesquisa existir e ficar visível (usando atributo ARIA/Role)
    try:
        # A barra de pesquisa do LinkedIn geralmente tem o placeholder 'Pesquisar' ou 'Search'
        search_input = page.get_by_placeholder("Pesquisar", exact=True).first
        # Fallback para inglês se o LinkedIn abrir em inglês
        if search_input.count() == 0:
            search_input = page.get_by_placeholder("Search", exact=True).first
            
        search_input.wait_for(state="visible", timeout=20000)
    except Exception:
        print("A barra de pesquisa demorou a aparecer. Atualizando e tentando focar novamente...")
        page.reload()
        search_input = page.get_by_placeholder("Pesquisar", exact=True).first
        if search_input.count() == 0:
            search_input = page.get_by_placeholder("Search", exact=True).first
        search_input.wait_for(state="visible", timeout=20000)

    # Foca na barra de pesquisa e limpa o texto
    search_input.click()
    search_input.fill("")
    
    # Digitação iterativa para forçar o dropdown de sugestões
    parts = profile_name.split()
    typed_text = ""
    
    # Simplificação: Digita apenas o primeiro nome e o sobrenome para ver as sugestões
    if len(parts) >= 2:
        typed_text = f"{parts[0]} "
        page.keyboard.type(typed_text)
        time.sleep(2) # Aguarda as sugestões
        
        # Lê as sugestões no dropdown
        # O LinkedIn agrupa sugestões em div[role='option']
        suggestions_locator = page.locator("div[role='option']")
        
        # Pega todos os textos das sugestões
        try:
            page.wait_for_selector("div[role='option']", timeout=5000)
            suggestions_count = suggestions_locator.count()
            
            for i in range(suggestions_count):
                item = suggestions_locator.nth(i)
                text = item.inner_text().lower()
                
                # Se encontrar o nome completo na sugestão (ignorando maiúsculas)
                if profile_name.lower() in text or "lancellotta" in text:
                    print(f"Encontrou sugestão para {profile_name}. Clicando...")
                    item.click()
                    
                    # Aguarda o perfil carregar (esperamos pelo cabeçalho de seção)
                    page.wait_for_selector("section > div > div > h2", timeout=15000)
                    return True
        except Exception as e:
            print(f"Dropdown de sugestões não apareceu ou deu erro: {e}")
    
    # Fallback: Se não encontrou no dropdown, faz a busca completa
    print("Sugestão não encontrada no dropdown. Realizando busca completa...")
    search_input.fill("")
    search_input.fill(profile_name)
    page.keyboard.press("Enter")
    
    # Espera a página de resultados
    try:
        page.wait_for_selector("span.entity-result__title-text a", timeout=10000)
        resultado = page.locator("span.entity-result__title-text a").first
        print("Clicando no primeiro resultado da busca...")
        resultado.click()
        return True
    except Exception as e:
        print(f"Não foi possível encontrar o perfil na busca completa: {e}")
        return False

def extract_section(page, section_title, url_keyword, h2_text):
    print(f"Extraindo {section_title}...")
    results = []
    try:
        # Encontra a seção principal
        section = page.locator(f'//section[.//h2[contains(., "{h2_text}")]]')
        if section.count() == 0:
            print(f"  Seção '{h2_text}' não encontrada no perfil.")
            return results
            
        import re
        # Busca âncoras ou botões que contenham os textos de 'ver mais'
        show_all_link = section.locator('a, button').filter(has_text=re.compile(r"Exibir|Mostrar|Show\s*all", re.IGNORECASE))
        clicked_show_all = False
        
        if show_all_link.count() > 0:
            link_to_click = show_all_link.last
            if link_to_click.is_visible():
                print(f"  Acessando página completa de {section_title}...")
                link_to_click.scroll_into_view_if_needed()
                time.sleep(1)
                link_to_click.click()
                try:
                    page.wait_for_url(re.compile(r".*details.*", re.IGNORECASE), timeout=15000)
                    time.sleep(2)
                    clicked_show_all = True
                except Exception as e:
                    print(f"  Aviso: URL não parece ter mudado para details: {e}")
                
        if clicked_show_all:
            # Rola para carregar a lista completa
            for _ in range(10):
                page.mouse.wheel(0, 800)
                time.sleep(0.5)
                
            # Remove rodapé, laterais e blocos de recomendação para o inner_text vir limpo
            page.evaluate('''() => {
                document.querySelectorAll('footer, aside, [data-view-name*="browsemap"], [data-view-name*="recommendation"]').forEach(el => el.remove());
            }''')
                
            # Na página details, tenta achar a pvs-list, senão pega do main inteiro (já limpo via evaluate)
            list_container = page.locator('main .pvs-list').first
            if list_container.count() == 0:
                list_container = page.locator('main').first
                
            if list_container.count() > 0:
                text = list_container.inner_text()
                # Processamento das linhas
                ignored_words = ["Exibir", "Mostrar", "Voltar", "Todos", "Conhecimento do", "Ferramentas", "Competências", "Mais", "Show all", "Recomendar competência", "Competência recomendada", "recomendações de competência", "Enviar mensagem", "Acesse", "Saiba mais", "Select language"]
                raw_lines = [line.strip() for line in text.split('\n') if line.strip()]
                clean_lines = [l for l in raw_lines if not any(l.lower().startswith(iw.lower()) for iw in ignored_words)]
                
                # Ignorar a primeira linha se for igual ao título da seção
                if clean_lines and clean_lines[0].lower() == h2_text.lower():
                    clean_lines.pop(0)

                # Agrupa a cada 2 linhas para ficar mais organizado na planilha, ou junta de forma linear
                for i in range(0, len(clean_lines) - 1, 2):
                    # Evita juntar itens muito curtos se parecerem desconexos, mas geralmente funciona bem
                    val = f"{clean_lines[i]} ({clean_lines[i+1]})"
                    if val not in results:
                        results.append(val)
            
            print(f"  Voltando ao perfil principal...")
            page.go_back()
            page.wait_for_selector(f'//section[.//h2[contains(., "{h2_text}")]]', timeout=15000)
            time.sleep(2)
            
        else:
            print(f"  Exibir tudo não encontrado. Extraindo itens visíveis...")
            # Remove blocos indesejados da seção
            page.evaluate('''() => {
                document.querySelectorAll('footer, aside, [data-view-name*="browsemap"], [data-view-name*="recommendation"]').forEach(el => el.remove());
            }''')
            
            # Foca na lista da seção
            list_container = section.locator('.pvs-list').first
            if list_container.count() == 0:
                list_container = section
                
            if list_container.count() > 0:
                text = list_container.inner_text()
            else:
                text = section.inner_text()
                
            ignored_words = ["Exibir", "Mostrar", "Voltar", "Todos", "Conhecimento do", "Ferramentas", "Competências", "Mais", "Show all", "Recomendar competência", "Competência recomendada", "recomendações de competência", "Enviar mensagem", "Acesse", "Saiba mais", "Select language"]
            raw_lines = [line.strip() for line in text.split('\n') if line.strip()]
            clean_lines = [l for l in raw_lines if not any(l.lower().startswith(iw.lower()) for iw in ignored_words)]
            
            if clean_lines and clean_lines[0].lower() == h2_text.lower():
                clean_lines.pop(0)
                        
            for i in range(0, len(clean_lines) - 1, 2):
                val = f"{clean_lines[i]} ({clean_lines[i+1]})"
                if val not in results:
                    results.append(val)
                        
    except Exception as e:
        print(f"  Erro ao extrair {section_title}: {e}")
        
    return results

def extract_profile_data(page):
    """Extrai Experiência, Formação Acadêmica e Competências usando os links de detalhes."""
    
    print("Iniciando extração. Rolando a página para carregar as seções...")
    for i in range(1, 15):
        page.mouse.wheel(0, 800)
        time.sleep(0.3)
        
    page.evaluate("window.scrollTo(0, 0)")
    time.sleep(1)
        
    data = {}
    data["Experiência"] = extract_section(page, "Experiência", "experience", "Experiência")
    data["Formação Acadêmica"] = extract_section(page, "Formação Acadêmica", "education", "Formação acadêmica")
    data["Competências"] = extract_section(page, "Competências", "skills", "Competências")

    return data

def main():
    print("Iniciando a Automação do LinkedIn...")
    results = []
    
    with sync_playwright() as p:
        # Iniciando o navegador (headless=False para você ver acontecendo)
        browser = p.chromium.launch(headless=False)
        context = browser.new_context() # Para não salvar a sessão permanentemente
        page = context.new_page()
        
        try:
            # 1. Login
            login_to_linkedin(page)
            
            # 2. Busca e Extração por Perfil
            for profile_name in PROFILES_TO_SEARCH:
                success = search_profile(page, profile_name)
                
                if success:
                    # Aguarda uns segundos para ter certeza que tudo no perfil carregou
                    time.sleep(3)
                    profile_data = extract_profile_data(page)
                    
                    # Salva no dicionário final
                    results.append({
                        "Nome do Perfil": profile_name,
                        "Experiência": " | ".join(profile_data["Experiência"]),
                        "Formação Acadêmica": " | ".join(profile_data["Formação Acadêmica"]),
                        "Competências": " | ".join(profile_data["Competências"])
                    })
                else:
                    results.append({
                        "Nome do Perfil": profile_name,
                        "Experiência": "Erro na busca",
                        "Formação Acadêmica": "Erro na busca",
                        "Competências": "Erro na busca"
                    })
                    
                # Retorna para o feed para o próximo perfil
                page.goto("https://www.linkedin.com/feed/")
                time.sleep(2)
                
        except Exception as e:
            print(f"Ocorreu um erro geral: {e}")
        finally:
            browser.close()
            
    # Gera a Planilha no Final
    if results:
        df = pd.DataFrame(results)
        output_file = "linkedin_perfis_extraidos.xlsx"
        df.to_excel(output_file, index=False)
        print(f"\nExtração concluída! Dados salvos na planilha: {output_file}")
    else:
        print("Nenhum dado foi extraído.")

if __name__ == "__main__":
    main()
