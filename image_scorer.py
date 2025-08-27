import streamlit as st
import shutil
import logging
import time
import json
from pathlib import Path
from typing import Dict, List, Any
from streamlit_shortcuts import shortcut_button
from PIL import Image

# --- 1. Logging and Backend Setup ---

# Set up comprehensive logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    handlers=[
        logging.FileHandler("scorer.log"),
        logging.StreamHandler()
    ]
)

# --- List of Scoring Criteria ---
SCORING_CRITERIA = [
    "Bad mask",
    "Detailed prompt bad (general)",
    "Wrong View (flatlay)",
    "Wrong view (model)",
    "Bad Crop"
]

def setup_output(output_path_str: str) -> Path:
    """Ensures the output directory exists and returns the path to the analysis file."""
    output_path = Path(output_path_str)
    output_path.mkdir(parents=True, exist_ok=True)
    analysis_file_path = output_path / "analysis.json"
    logging.info(f"Output path configured. Analysis file is at: {analysis_file_path}")
    return analysis_file_path

def find_image_sets(base_data_path_str: str) -> List[Dict[str, Any]]:
    """Finds image sets based on filename prefix before the first underscore."""
    base_path = Path(base_data_path_str)
    
    # Try multiple possible folder names for flexibility
    possible_flatlay_dirs = ["flatlay-cropped", "product", "flatlay"]
    possible_model_dirs = ["on-model-cropped", "model", "on-model"]
    possible_mask_dirs = ["overlaid-mask-cropped", "mask", "masks"]
    
    def find_existing_dir(possible_dirs):
        for dir_name in possible_dirs:
            dir_path = base_path / dir_name
            if dir_path.exists() and dir_path.is_dir():
                return dir_path
        return None
    
    flatlay_dir = find_existing_dir(possible_flatlay_dirs)
    model_dir = find_existing_dir(possible_model_dirs)
    mask_dir = find_existing_dir(possible_mask_dirs)
    
    def get_key(p: Path) -> str: return p.stem.split('_')[0]
    
    try:
        flatlay_images = {get_key(p): p for p in flatlay_dir.glob('*') if p.is_file()} if flatlay_dir else {}
        model_images = {get_key(p): p for p in model_dir.glob('*') if p.is_file()} if model_dir else {}
        mask_images = {get_key(p): p for p in mask_dir.glob('*') if p.is_file()} if mask_dir else {}
    except OSError as e:
        st.error(f"Error reading files. Error: {e}"); logging.error(f"File reading error: {e}"); return []
    
    all_keys = sorted(list(set(flatlay_images.keys()) | set(model_images.keys()) | set(mask_images.keys())))
    image_sets = [{"name": key, "flatlay_path": flatlay_images.get(key), "model_path": model_images.get(key), "mask_path": mask_images.get(key)} for key in all_keys]
    
    # Allow sets with at least flatlay and model images (mask is optional)
    complete_sets = [s for s in image_sets if s["flatlay_path"] and s["model_path"]]
    
    logging.info(f"Found {len(complete_sets)} complete image sets (flatlay + model). Mask images: {'available' if mask_dir else 'not found'}.")
    return complete_sets

def load_analysis_data(path: Path) -> dict:
    if path.exists():
        try:
            with open(path, 'r') as f: return json.load(f)
        except json.JSONDecodeError: return {}
    return {}

def save_analysis_data(path: Path, data: dict):
    with open(path, 'w') as f: json.dump(data, f, indent=4)
    logging.info(f"Saved analysis data for {len(data)} images.")

# --- 2. Action Functions ---

def reset_current_scores():
    """Initializes or resets the scores for the currently viewed image."""
    st.session_state.current_scores = {key: False for key in SCORING_CRITERIA}

def navigate(direction: int):
    new_index = st.session_state.current_index + direction
    if 0 <= new_index < len(st.session_state.image_sets):
        st.session_state.current_index = new_index
        reset_current_scores() # Reset for the new image

def save_and_next():
    """Saves the current scores to the JSON file and advances."""
    if st.session_state.current_index < len(st.session_state.image_sets):
        st.session_state.action_timestamps.append(time.time()) # Track time
        current_set = st.session_state.image_sets[st.session_state.current_index]
        image_id = current_set['name']
        analysis_data = load_analysis_data(st.session_state.analysis_file_path)
        analysis_data[image_id] = st.session_state.current_scores
        save_analysis_data(st.session_state.analysis_file_path, analysis_data)
        logging.info(f"SAVED score for: {image_id} - {st.session_state.current_scores}")
        st.session_state.current_index += 1
        reset_current_scores() # Reset for the new image

def set_default_output_path():
    """Sets output to a 'scoring' folder inside the base data folder."""
    if st.session_state.base_data_path:
        st.session_state.output_path = str(Path(st.session_state.base_data_path) / "scoring")
    else:
        st.warning("Please select a Base Data Folder first.")

# --- 3. Streamlit UI and State Initialization ---

st.set_page_config(layout="wide")
st.title("Pixit's Fashion Image Scorer")

# Initialize session state
for key in ['current_index', 'image_sets', 'analysis_file_path', 'paths_validated', 'base_data_path', 'output_path', 'current_scores', 'action_timestamps']:
    if key not in st.session_state:
        st.session_state[key] = [] if any(k in key for k in ['sets', 'timestamps']) else {} if 'scores' in key else 0 if 'index' in key else False if 'validated' in key else ""

# --- Sidebar UI ---
with st.sidebar:
    st.header("Configuration")
    with st.expander("How to get a folder path"): st.markdown("""1. Open **Finder**. 2. Right-click on a folder. 3. Hold **Option (⌥)**. 4. Click **"Copy ... as Pathname"**. 5. Paste below.""")
    st.session_state.base_data_path = st.text_input("1. Paste Path to Base Data Folder", st.session_state.base_data_path)
    
    col1, col2 = st.columns([3, 1]); col1.text_input("2. Paste Path for Output Folder", st.session_state.output_path, label_visibility="collapsed", key="output_path_input"); col2.button("Default", on_click=set_default_output_path, help="Sets output to a 'scoring/' folder inside your base data folder.")
    st.session_state.output_path = st.session_state.output_path_input
    
    num_to_load = st.number_input("3. Number of new images to score", min_value=1, max_value=500, value=50)
    st.divider()

    if st.button("Load & Prepare for Scoring", use_container_width=True):
        if st.session_state.base_data_path and st.session_state.output_path:
            st.session_state.analysis_file_path = setup_output(st.session_state.output_path)
            all_sets = find_image_sets(st.session_state.base_data_path)
            analysis_data = load_analysis_data(st.session_state.analysis_file_path); scored_ids = set(analysis_data.keys())
            unscored_sets = [s for s in all_sets if s['name'] not in scored_ids]
            st.session_state.image_sets = unscored_sets[:num_to_load]
            st.session_state.current_index = 0
            st.session_state.paths_validated = True
            st.session_state.action_timestamps = []
            reset_current_scores()
            if not st.session_state.image_sets: st.warning("No new, unscored images found!")
            else: st.success(f"Loaded {len(st.session_state.image_sets)} new images to score.")
            st.rerun()
        else:
            st.error("Please provide both a base data path and an output path.")

# --- 4. Main Content Area ---
if not st.session_state.paths_validated or not st.session_state.image_sets:
    st.header("Welcome!"); st.write("Use the sidebar to configure your folders and click 'Load & Prepare for Scoring'.")
else:
    if st.session_state.current_index >= len(st.session_state.image_sets):
        st.success("🎉 Batch complete! 🎉"); st.write("Click 'Load & Prepare' in the sidebar to load another batch."); st.balloons()
    else:
        current_set = st.session_state.image_sets[st.session_state.current_index]
        st.info(f"Scoring Image {st.session_state.current_index + 1} of {len(st.session_state.image_sets)}: Current Image ID is [{current_set['name']}]")
        
        # Time estimate display
        time_placeholder = st.empty()
        if len(st.session_state.action_timestamps) >= 2:
            deltas = [st.session_state.action_timestamps[i] - st.session_state.action_timestamps[i-1] for i in range(1, len(st.session_state.action_timestamps))]; avg_time = sum(deltas) / len(deltas); remaining_items = len(st.session_state.image_sets) - st.session_state.current_index; remaining_seconds = avg_time * remaining_items; remaining_minutes = remaining_seconds / 60
            time_placeholder.progress(st.session_state.current_index / len(st.session_state.image_sets), text=f"Estimated time remaining: ~{remaining_minutes:.1f} minutes (Avg: {avg_time:.2f}s/pair)")
        
        # Image display with padding - handle optional mask
        if current_set['mask_path']:
            # Show all 3 images if mask is available
            _left, col1, col2, col3, _right = st.columns([1, 2, 2, 2, 1])
            image_data = [(col1, current_set['flatlay_path'], "Flat Lay"), (col2, current_set['model_path'], "On Model"), (col3, current_set['mask_path'], "Overlaid Mask")]
        else:
            # Show only 2 images if no mask
            _left, col1, col2, _right = st.columns([1, 3, 3, 1])
            image_data = [(col1, current_set['flatlay_path'], "Product/Flat Lay"), (col2, current_set['model_path'], "On Model")]
        
        for col, path, title in image_data:
            with col:
                st.subheader(title)
                if path and path.exists():
                    try: st.image(Image.open(path), use_container_width=True)
                    except Exception as e: st.error(f"Could not display image: {path.name}"); logging.error(f"Pillow error: {e}")
                else:
                    st.warning(f"Image not found: {title}")
        st.divider()
        
        # Scoring criteria display and keyboard shortcuts
        st.subheader("Scoring Criteria (Press 1-5 to toggle)")
        score_cols = st.columns(len(SCORING_CRITERIA))
        for i, criterion in enumerate(SCORING_CRITERIA):
            with score_cols[i]:
                is_flagged = st.session_state.current_scores.get(criterion, False)
                label = f"{'🟥' if is_flagged else '🟩'} {criterion}"
                # Invisible buttons that capture the keyboard shortcut
                if shortcut_button(label, str(i + 1), f"Toggle '{criterion}'"):
                    st.session_state.current_scores[criterion] = not is_flagged
                    st.rerun()
        st.divider()

        # Main action buttons
        _b_spacer, b_col1, b_col2, b_col3, _b_spacer2 = st.columns([2, 2, 1, 1, 2])
        with b_col1:
            if shortcut_button("💾 Save & Next (S)", "s", "Save score and move to the next image", use_container_width=True, type="primary"):
                save_and_next(); st.rerun()
        with b_col2:
            if shortcut_button("⬅️ Previous (K)", "k", "Go to previous (does not save)", use_container_width=True):
                navigate(-1); st.rerun()
        with b_col3:
            if shortcut_button("Next ➡️ (L)", "l", "Go to next (does not save)", use_container_width=True):
                navigate(1); st.rerun()