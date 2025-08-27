import streamlit as st
import shutil
import logging
import time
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
        logging.FileHandler("image_sorter.log"),
        logging.StreamHandler()
    ]
)

def setup_directories(base_output_path: str) -> Dict[str, Path]:
    """Creates all necessary subdirectories, including the 'sideview' folder."""
    base_path = Path(base_output_path)
    paths = {
        "final_flatlay": base_path / "final_flatlay",
        "final_model": base_path / "final_model",
        "discard": base_path / "discarded",
        "sideview": base_path / "sideview",
        "non_matching_flatlay": base_path / "non_matching_flatlay",
        "non_matching_model": base_path / "non_matching_model",
    }
    for folder in paths.values():
        folder.mkdir(parents=True, exist_ok=True)
    logging.info(f"All output directories are configured in: {base_path}")
    return paths

def find_image_pairs(flatlay_dir: str, model_dir: str) -> List[Dict[str, Any]]:
    """Matches images based on the filename before the first underscore."""
    def get_key(p: Path) -> str:
        return p.stem.split('_')[0]
    try:
        flatlay_images = {get_key(p): p for p in Path(flatlay_dir).glob('*') if p.is_file()}
        model_images = {get_key(p): p for p in Path(model_dir).glob('*') if p.is_file()}
    except (IndexError, OSError) as e:
        st.error(f"Error reading files. Ensure paths are correct. Error: {e}")
        logging.error(f"File reading error: {e}")
        return []
    all_image_keys = sorted(list(set(flatlay_images.keys()) | set(model_images.keys())))
    image_pairs = [{"name": key, "flatlay_path": flatlay_images.get(key), "model_path": model_images.get(key)} for key in all_image_keys]
    logging.info(f"Found {len(image_pairs)} unique pairs/singles.")
    return image_pairs

# --- 2. Action Functions ---

def _track_action_and_get_pair():
    """Helper to reduce code duplication in action functions."""
    if st.session_state.current_index < len(st.session_state.image_pairs):
        st.session_state.action_timestamps.append(time.time())
        return st.session_state.image_pairs[st.session_state.current_index]
    return None

def navigate(direction: int):
    new_index = st.session_state.current_index + direction
    if 0 <= new_index < len(st.session_state.image_pairs):
        st.session_state.current_index = new_index

def approve_pair():
    pair = _track_action_and_get_pair()
    if pair:
        shutil.move(str(pair["flatlay_path"]), st.session_state.dest_folders["final_flatlay"])
        shutil.move(str(pair["model_path"]), st.session_state.dest_folders["final_model"])
        logging.info(f"APPROVED: {pair['name']}")
        st.session_state.current_index += 1

def discard_pair():
    pair = _track_action_and_get_pair()
    if pair:
        shutil.move(str(pair["flatlay_path"]), st.session_state.dest_folders["discard"])
        shutil.move(str(pair["model_path"]), st.session_state.dest_folders["discard"])
        logging.warning(f"DISCARDED: {pair['name']}")
        st.session_state.current_index += 1

def sideview_pair():
    """Function to handle moving pairs to the 'sideview' folder."""
    pair = _track_action_and_get_pair()
    if pair:
        shutil.move(str(pair["flatlay_path"]), st.session_state.dest_folders["sideview"])
        shutil.move(str(pair["model_path"]), st.session_state.dest_folders["sideview"])
        logging.info(f"SIDE VIEW: {pair['name']}")
        st.session_state.current_index += 1

def set_default_output_path():
    """Sets the output path to be a peer of the flatlay folder."""
    if st.session_state.flatlay_path:
        p = Path(st.session_state.flatlay_path)
        st.session_state.output_path = str(p.parent / "output")
    else:
        st.warning("Please select a flatlay folder first.")

# --- 3. Streamlit UI and State Initialization ---

st.set_page_config(layout="wide")
st.title("Pixit's Fashion Image Categorizer")

# Initialize session state
for key in ['current_index', 'image_pairs', 'dest_folders', 'paths_validated', 'non_matching_flatlays', 'non_matching_models', 'flatlay_path', 'model_path', 'output_path', 'output_path_input', 'action_timestamps']:
    if key not in st.session_state:
        st.session_state[key] = [] if any(k in key for k in ['pairs', 'flatlays', 'models', 'timestamps']) else {} if 'folders' in key else 0 if 'index' in key else False if 'validated' in key else ""

# --- Sidebar UI ---
with st.sidebar:
    st.header("Configuration")
    with st.expander("How to get a folder path", expanded=False): st.markdown("""1. Open **Finder**. 2. Right-click on a folder. 3. Hold **Option (⌥)**. 4. Click **"Copy ... as Pathname"**. 5. Paste below.""")

    st.subheader("Input Folders")
    st.session_state.flatlay_path = st.text_input("1. Paste Path to Flat Lay Images", st.session_state.flatlay_path)
    st.session_state.model_path = st.text_input("2. Paste Path to Model Images", st.session_state.model_path)

    st.subheader("Output Folder")
    col1, col2 = st.columns([3, 1]); col1.text_input("3. Paste Path for Main Output Folder", st.session_state.output_path, label_visibility="collapsed", key="output_path_input"); col2.button("Default", on_click=set_default_output_path, help="Sets output to a folder named 'output' next to your flatlay folder.")
    st.session_state.output_path = st.session_state.output_path_input

    st.divider()

    # Main action buttons
    if st.button("Load & Prepare for Review", use_container_width=True):
        if all([st.session_state.flatlay_path, st.session_state.model_path, st.session_state.output_path]):
            st.session_state.dest_folders = setup_directories(st.session_state.output_path); all_pairs = find_image_pairs(st.session_state.flatlay_path, st.session_state.model_path); st.session_state.image_pairs = [p for p in all_pairs if p['flatlay_path'] and p['model_path']]; st.session_state.current_index = 0; st.session_state.paths_validated = True; st.session_state.action_timestamps = []; st.success(f"Found {len(st.session_state.image_pairs)} complete pairs."); st.rerun()
        else:
            st.error("Please provide all three paths.")

    if st.button("Find Non-Matching Files", use_container_width=True):
        if all([st.session_state.flatlay_path, st.session_state.model_path, st.session_state.output_path]):
            all_pairs = find_image_pairs(st.session_state.flatlay_path, st.session_state.model_path); st.session_state.non_matching_flatlays = [p['flatlay_path'] for p in all_pairs if p['flatlay_path'] and not p['model_path']]; st.session_state.non_matching_models = [p['model_path'] for p in all_pairs if p['model_path'] and not p['flatlay_path']]
            if not st.session_state.non_matching_flatlays and not st.session_state.non_matching_models: st.info("No non-matching files were found.")
        else:
            st.error("Please provide all three paths.")
    
    # Confirmation logic for moving non-matching files
    if st.session_state.non_matching_flatlays or st.session_state.non_matching_models:
        st.warning("Confirmation Required"); st.write(f"Found **{len(st.session_state.non_matching_flatlays)}** non-matching flat lays."); st.write(f"Found **{len(st.session_state.non_matching_models)}** non-matching models.")
        c1, c2 = st.columns(2)
        if c1.button("Confirm & Move", type="primary", use_container_width=True):
            st.session_state.dest_folders = setup_directories(st.session_state.output_path)
            for f in st.session_state.non_matching_flatlays: shutil.move(str(f), st.session_state.dest_folders["non_matching_flatlay"]); logging.warning(f"MOVED non-matching flatlay: {f.name}")
            for f in st.session_state.non_matching_models: shutil.move(str(f), st.session_state.dest_folders["non_matching_model"]); logging.warning(f"MOVED non-matching model: {f.name}")
            st.success("All non-matching files moved."); st.session_state.non_matching_flatlays, st.session_state.non_matching_models = [], []; st.rerun()
        if c2.button("Cancel", use_container_width=True):
            st.session_state.non_matching_flatlays, st.session_state.non_matching_models = [], []; st.rerun()

# --- 4. Main Content Area ---
if not st.session_state.paths_validated or not st.session_state.image_pairs:
    st.header("Welcome!"); st.write("Use the sidebar to configure your folders and click 'Load & Prepare for Review'.")
else:
    if st.session_state.current_index >= len(st.session_state.image_pairs):
        st.success("🎉 All images have been processed! 🎉"); st.balloons()
    else:
        current_pair = st.session_state.image_pairs[st.session_state.current_index]
        st.info(f"Reviewing Pair {st.session_state.current_index + 1} of {len(st.session_state.image_pairs)}: Current Pair name/id is [{current_pair['name']}]")
        
        time_placeholder = st.empty()
        if len(st.session_state.action_timestamps) >= 2:
            deltas = [st.session_state.action_timestamps[i] - st.session_state.action_timestamps[i-1] for i in range(1, len(st.session_state.action_timestamps))]; avg_time = sum(deltas) / len(deltas); remaining_items = len(st.session_state.image_pairs) - st.session_state.current_index; remaining_seconds = avg_time * remaining_items; remaining_minutes = remaining_seconds / 60
            # Enhanced time estimate text
            time_placeholder.progress(st.session_state.current_index / len(st.session_state.image_pairs), text=f"Estimated time remaining: ~{remaining_minutes:.1f} minutes (Avg: {avg_time:.2f}s/pair)")
        
        # Updated layout with more padding
        _left_spacer, col1, col2, _right_spacer = st.columns([2, 3, 3, 2])
        fixed_height = 640 # Updated fixed height
        
        for col, path, title in [(col1, current_pair['flatlay_path'], "Flat Lay"), (col2, current_pair['model_path'], "Model")]:
            with col:
                st.subheader(title)
                if path and path.exists():
                    try:
                        img = Image.open(path)
                        aspect_ratio = img.width / img.height
                        new_width = int(aspect_ratio * fixed_height)
                        resized_img = img.resize((new_width, fixed_height))
                        st.image(resized_img, use_container_width=True)
                    except Exception as e:
                        st.error(f"Could not display image: {path.name}"); logging.error(f"Pillow could not open {path.name}: {e}")

        # Updated action button layout and shortcuts
        st.write(""); b_col1, b_col2, b_col3, b_col4, b_col5 = st.columns(5)
        with b_col1:
            if shortcut_button("✅ Approve (A)", "a", "Approve"): approve_pair(); st.rerun()
        with b_col2:
            if shortcut_button("❌ Discard (D)", "d", "Discard"): discard_pair(); st.rerun()
        with b_col3:
            if shortcut_button("↪️ Side View (S)", "s", "Move to Side View folder"): sideview_pair(); st.rerun()
        with b_col4:
            if shortcut_button("⬅️ Previous (K)", "k", "Previous"): navigate(-1); st.rerun()
        with b_col5:
            if shortcut_button("Next ➡️ (L)", "l", "Next"): navigate(1); st.rerun()