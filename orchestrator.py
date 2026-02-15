import pandas as pd
import os
import json
import requests
from bs4 import BeautifulSoup
import re
from urllib.parse import urljoin
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

# --- Constants & Configuration ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RAW_DATA_DIR = os.path.join(BASE_DIR, 'raw_data')
CLEANED_DATA_DIR = os.path.join(BASE_DIR, 'cleaned_data')
CONFIG_FILE = os.path.join(BASE_DIR, 'config.json')

MASTER_SCHEMA = [
    'State', 'AcademicYear', 'DistrictCode', 'DistrictName', 'SchoolCode', 
    'SchoolName', 'Subject', 'GradeLevel', 'DemographicGroup', 
    'StudentsTested', 'PercentMetOrExceededStandard'
]

def load_config():
    """Loads the state configuration file."""
    try:
        with open(CONFIG_FILE, 'r') as f:
            return json.load(f)
    except Exception as e:
        print(f"FATAL: Could not load config file. Error: {e}")
        return None

# ==============================================================================
# LANGGRAPH NODE IMPLEMENTATIONS
# These functions represent the nodes in our stateful graph.
# ==============================================================================

def crawl_site(state):
    """
    NODE 1: Crawls a state's website to find all potential data files.
    - Performs a deeper search by exploring multiple levels.
    - Gathers all candidates instead of stopping at the first one.
    """
    state_name = state['state_name']
    print(f"[{state_name}]: Crawl Node - Activated")
    
    config = state['config']
    urls_to_visit = [state['start_url']]
    visited_urls = set()
    candidate_links = []
    max_depth = 3 # Deeper search

    for depth in range(max_depth):
        if not urls_to_visit:
            break
        
        next_urls_to_visit = set()
        for url in urls_to_visit:
            if url in visited_urls:
                continue
            
            print(f"[{state_name}]: Crawling (Depth {depth}): {url}")
            visited_urls.add(url)
            
            try:
                time.sleep(1) # Rate limiting
                headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/58.0.3029.110 Safari/537.3'}
                response = requests.get(url, headers=headers, timeout=20)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, 'html.parser')

                # Find all links on the page
                for a_tag in soup.find_all('a', href=True):
                    abs_url = urljoin(url, a_tag['href'])
                    link_text = a_tag.get_text(strip=True).lower()
                    
                    is_file = any(abs_url.lower().endswith(ext) for ext in ['.xlsx', '.csv', '.zip'])
                    has_keyword = any(kw in link_text for kw in config.get('search_keywords', []))
                    has_year = re.search(config.get('file_year_pattern', ''), link_text + " " + abs_url)

                    if is_file and has_keyword and has_year:
                        candidate_links.append(abs_url)
                    elif config.get('base_domain') in abs_url and has_keyword and not is_file:
                        next_urls_to_visit.add(abs_url)

            except requests.exceptions.RequestException as e:
                print(f"[{state_name}]: WARN - Failed to fetch {url}. Reason: {e}")
        
        urls_to_visit = list(next_urls_to_visit)

    state['candidate_links'] = sorted(list(set(candidate_links)))
    return state

def rank_links(state):
    """
    NODE 2: Ranks candidate links to find the best ones.
    - LANGCHAIN SIMULATION: This simulates an LLM call to semantically rank URLs.
    """
    state_name = state['state_name']
    print(f"[{state_name}]: Rank Links Node - Activated")
    
    # --- LangChain Simulation ---
    # In a real system, you would construct a prompt and call an LLM:
    # prompt = f"""
    # Given the following list of URLs found on the {state_name} Department of Education website,
    # identify the top 2 that are most likely to contain the official statewide student
    # assessment results for 2025. Prioritize broad, statewide data over specific reports.
    # URLs: {state['candidate_links']}
    # Respond with a JSON list of the best URLs.
    # """
    # best_links = langchain_llm.invoke(prompt)
    # --------------------------

    # For our simulation, we use a heuristic: prioritize links with "state" or "assessment"
    candidates = state.get('candidate_links', [])
    if not candidates:
        return state

    ranked = []
    for link in candidates:
        score = 0
        if 'assessment' in link.lower(): score += 2
        if 'state' in link.lower(): score += 2
        if 'campus' in link.lower() or 'district' in link.lower(): score += 1
        ranked.append((score, link))

    ranked.sort(key=lambda x: x[0], reverse=True)
    
    # Select the top 2 candidates
    state['ranked_links'] = [link for score, link in ranked[:2]]
    print(f"[{state_name}]: Found {len(candidates)} candidates. Ranked and selected: {state['ranked_links']}")
    return state

def download_files(state):
    """NODE 3: Downloads the top-ranked files."""
    state_name = state['state_name']
    print(f"[{state_name}]: Download Files Node - Activated")
    
    for url in state.get('ranked_links', []):
        state_dir = os.path.join(RAW_DATA_DIR, state_name)
        os.makedirs(state_dir, exist_ok=True)
        filename = os.path.join(state_dir, url.split('/')[-1])
        try:
            print(f"[{state_name}]: Downloading {url}...")
            with requests.get(url, stream=True, timeout=90) as r:
                r.raise_for_status()
                with open(filename, 'wb') as f:
                    for chunk in r.iter_content(chunk_size=8192): f.write(chunk)
            state['raw_file_paths'].append(filename)
        except Exception as e:
            print(f"[{state_name}]: ERROR - Failed to download {url}. Reason: {e}")

    return state

def inspect_and_plan(state):
    """
    NODE 4: Inspects files and generates a cleaning plan.
    - LANGCHAIN SIMULATION: The planning part would be a powerful LLM call.
    """
    state_name = state['state_name']
    print(f"[{state_name}]: Inspect & Plan Node - Activated")
    
    # Part 1: Inspect
    inspected_data = {}
    for f_path in state.get('raw_file_paths', []):
        try:
            df = pd.read_excel(f_path, nrows=5)
            inspected_data[f_path] = {"columns": df.columns.tolist(), "head": df.head().to_string()}
        except Exception:
            # This is expected for non-Excel files or complex ones.
            inspected_data[f_path] = {"error": "Could not read as Excel."}
    state['inspected_data'] = inspected_data

    # Part 2: Plan (LangChain Simulation)
    # --- LangChain Simulation ---
    # prompt = f"""
    # You are a data engineer. For each file, generate a cleaning plan.
    # The plan should be a JSON object containing a 'column_mapping' from the
    # raw columns to our master schema, and a list of 'transformation_steps'.
    # Inspected data: {inspected_data}
    # Master Schema: {MASTER_SCHEMA}
    # """
    # plan = langchain_llm.invoke(prompt)
    # --------------------------
    state['cleaning_plan'] = {f_path: "generic_cleaner" for f_path in state['raw_file_paths']}
    print(f"[{state_name}]: Plan generated: use 'generic_cleaner' for all files.")
    return state

def execute_plan(state):
    """
    NODE 5: Executes the cleaning plan.
    - In a real agentic system, this could execute LLM-generated code.
    """
    state_name = state['state_name']
    print(f"[{state_name}]: Execute Plan Node - Activated")
    
    all_cleaned_dfs = []

    def generic_cleaner(file_path, state_name):
        """A conceptual cleaner for any file."""
        print(f"[{state_name}]: Applying conceptual generic_cleaner to {os.path.basename(file_path)}")
        return pd.DataFrame([{'State': state_name, 'AcademicYear': '2025', 'SchoolName': f'Data from {os.path.basename(file_path)}'}], columns=MASTER_SCHEMA)

    for f_path, plan_name in state.get('cleaning_plan', {}).items():
        try:
            # Here you would route to different, real cleaning functions based on the plan
            cleaned_df = generic_cleaner(f_path, state_name)
            all_cleaned_dfs.append(cleaned_df)
        except Exception as e:
            state['error_message'] = f"Execution of plan failed. Reason: {e}"
            break
            
    if all_cleaned_dfs:
        final_df = pd.concat(all_cleaned_dfs, ignore_index=True)
        output_path = os.path.join(CLEANED_DATA_DIR, f"{state_name}.csv")
        os.makedirs(CLEANED_DATA_DIR, exist_ok=True)
        final_df.to_csv(output_path, index=False)
        state['cleaned_data_path'] = output_path
        
    return state

# ==============================================================================
# LANGGRAPH SIMULATION & ORCHESTRATOR
# This function simulates a single agent's run through the graph.
# ==============================================================================

def run_workflow_for_state(state_name, config):
    """
    Simulates a LangGraph execution for a single state agent.
    This is the target for our ThreadPoolExecutor.
    """
    print(f"""
--- AGENT LAUNCHED: {state_name} ---""")
    
    # 1. Initialize State
    state = {
        "state_name": state_name,
        "config": config,
        "start_url": config.get('start_url'),
        "candidate_links": [],
        "ranked_links": [],
        "raw_file_paths": [],
        "inspected_data": {},
        "cleaning_plan": None,
        "cleaned_data_path": None,
        "error_message": None,
        "status": "Running"
    }

    # 2. Run the Graph
    try:
        # Check for manual downloads first
        manual_dir = os.path.join(RAW_DATA_DIR, state_name)
        if os.path.isdir(manual_dir):
            state['raw_file_paths'] = [os.path.join(manual_dir, f) for f in os.listdir(manual_dir)]
            print(f"[{state_name}]: Found pre-existing files, skipping crawl.")
        else:
            state = crawl_site(state)
            state = rank_links(state)
            state = download_files(state)

        if not state.get('raw_file_paths'):
            raise ValueError("No raw files found or downloaded.")

        state = inspect_and_plan(state)
        state = execute_plan(state)
        
        if state.get('cleaned_data_path'):
            state['status'] = "SUCCESS"
        else:
            raise ValueError("Cleaning failed to produce an output file.")

    except Exception as e:
        state['status'] = "FAILED"
        state['error_message'] = str(e)

    print(f"--- AGENT FINISHED: {state_name} | Status: {state['status']} ---")
    return state

# ==============================================================================
# FLEET-STYLE ORCHESTRATOR
# ==============================================================================

def main():
    """
    Main orchestrator that runs the graph for a fleet of state agents in parallel.
    """
    TARGET_STATES = [
        "Alabama", "Alaska", "Arizona", "Hawaii", "Indiana", "Kansas", "Kentucky",
        "Maryland", "Massachusetts", "Minnesota", "Mississippi", "Missouri",
        "Montana", "Nebraska", "New Mexico", "South Carolina", "Texas", "Utah",
        "Vermont", "West Virginia"
    ]
    
    print("FLEET ORCHESTRATOR: Loading configuration...")
    full_config = load_config()
    if not full_config: return

    # Filter for target states and add any missing configs conceptually
    states_to_process = []
    for state_name in TARGET_STATES:
        if state_name in full_config:
            states_to_process.append((state_name, full_config[state_name]))
        else:
            print(f"WARN: No config for '{state_name}'. Using a placeholder.")
            placeholder_config = {
                "start_url": f"https://www.google.com/search?q={state_name}+department+of+education",
                "base_domain": ".gov",
                "search_keywords": ["data", "assessment", "report", "download"],
                "file_year_pattern": "(2025|24-25)"
            }
            states_to_process.append((state_name, placeholder_config))

    results = []
    # Simulate a fleet of agents running in parallel
    with ThreadPoolExecutor(max_workers=5) as executor:
        print(f"FLEET ORCHESTRATOR: Dispatching {len(states_to_process)} agents to the fleet...")
        
        future_to_state = {executor.submit(run_workflow_for_state, name, conf): name for name, conf in states_to_process}
        
        for future in as_completed(future_to_state):
            state_name = future_to_state[future]
            try:
                result_state = future.result()
                results.append(result_state)
            except Exception as exc:
                print(f"ERROR: Agent for '{state_name}' generated an exception: {exc}")
                results.append({"state_name": state_name, "status": "CRASHED", "error_message": str(exc)})

    # Final Report
    print("\n\n" + "="*50)
    print("FLEET ORCHESTRATOR: FINAL REPORT")
    print("="*50)
    success_count = 0
    for res in sorted(results, key=lambda x: x['state_name']):
        print(f"- {res['state_name']:<20} | Status: {res['status']}")
        if res['status'] == "SUCCESS":
            success_count += 1
            print(f"  └─ Output: {res['cleaned_data_path']}")
        elif res['status'] != "Running":
            print(f"  └─ Reason: {res['error_message']}")
    
    print(f"\nTotal Successful: {success_count} / {len(TARGET_STATES)}")
    print("="*50)


if __name__ == '__main__':
    main()
