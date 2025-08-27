import streamlit as st
import json
from pathlib import Path
import pandas as pd
from PIL import Image
from typing import Dict

# --- Self-contained placeholder image ---
MISSING_IMAGE_PLACEHOLDER = "data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iNDAwIiBoZWlnaHQ9IjQwMCIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj48cmVjdCB3aWR0aD0iMTAwJSIgaGVpZ2h0PSIxMDAlIiBmaWxsPSIjZWRlZGVkIiAvPjx0ZXh0IHg9IjUwJSIgeT0iNTAlIiBmb250LWZhbWlseT0iQXJpYWwsIHNhbnMtc2VyaWYiIGZvbnQtc2l6ZT0iMjRweCIgdGV4dC1hbmNob3I9Im1pZGRsZSIgZmlsbD0iIzgwODA4MCIgZHk9Ii4zZW0iPk1pc3NpbmcgSW1hZ2U8L3RleHQ+PC9zdmc+"

# --- CORRECTED: This list now matches the main scorer app ---
SCORING_CRITERIA = [
    "Bad mask",
    "Prompt bad (general)",
    "Wrong View (flatlay)",
    "Wrong view (model)",
    "Bad Crop"
]

@st.cache_data
def get_image_path_maps(_base_path_str: str) -> Dict[str, Dict[str, Path]]:
    """
    Scans the image directories once and creates a mapping from the prefix ID
    to the full Path object for each image type.
    """
    base_path = Path(_base_path_str)
    path_maps = {"flatlay": {}, "model": {}, "mask": {}}
    
    def get_key(p: Path) -> str:
        return p.stem.split('_')[0]

    for image_type, dir_name in [
        ("flatlay", "flatlay-cropped"),
        ("model", "on-model-cropped"),
        ("mask", "overlaid-mask-cropped"),
    ]:
        image_dir = base_path / dir_name
        if image_dir.exists():
            for f in image_dir.glob('*'):
                if f.is_file():
                    path_maps[image_type][get_key(f)] = f
    return path_maps

def toggle_visibility(criterion=None, state=None):
    """Manages the visibility state for image groups."""
    if 'visibility' not in st.session_state:
        st.session_state.visibility = {key: False for key in SCORING_CRITERIA}
    if criterion:
        st.session_state.visibility[criterion] = not st.session_state.visibility[criterion]
    elif state is not None:
        for key in st.session_state.visibility:
            st.session_state.visibility[key] = state

def load_data(file_path_or_buffer):
    """Loads and returns data from a file path or an uploaded file buffer."""
    data = json.load(file_path_or_buffer)
    metadata = data.get("metadata", {})
    scores = data.get("scores", {})
    base_path_str = metadata.get("base_data_path")
    return scores, base_path_str

st.set_page_config(layout="wide")
st.title("📊 Scoring Analysis")

# --- Data Loading Logic ---
scores, base_path_str = None, None

# 1. Try to get the path from the main Scorer page's session state
if 'analysis_file_path' in st.session_state and st.session_state.analysis_file_path:
    analysis_path = Path(st.session_state.analysis_file_path)
    if analysis_path.exists():
        st.success(f"Automatically loaded analysis file from the Scorer page: `{analysis_path.name}`")
        if st.button("Reload Data"): # Add a reload button
            st.cache_data.clear() # Clear cache to force reload
        with open(analysis_path, 'r') as f:
            scores, base_path_str = load_data(f)
    else:
        st.warning("Analysis path from Scorer page was found, but the file does not exist. Please provide it manually.")

# 2. If not loaded automatically, provide manual options as fallbacks
if scores is None:
    st.info("To begin, provide your `analysis.json` file using one of the options below.")
    json_path_input = st.text_input("Option A: Paste the full path to your analysis.json file")
    uploaded_file = st.file_uploader("Option B: Upload your analysis.json file", type="json")
    
    if json_path_input:
        analysis_path = Path(json_path_input)
        if analysis_path.exists():
            with open(analysis_path, 'r') as f:
                scores, base_path_str = load_data(f)
    elif uploaded_file:
        scores, base_path_str = load_data(uploaded_file)

# --- Main Analysis Display ---
if scores and base_path_str:
    path_maps = get_image_path_maps(base_path_str)
    
    # Calculate error distributions
    error_counts = {criterion: 0 for criterion in SCORING_CRITERIA}
    error_images = {criterion: [] for criterion in SCORING_CRITERIA}
    total_scored = len(scores)

    for image_id, score_data in scores.items():
        # Check if score_data contains any True values
        if any(score_data.values()):
            for criterion, is_flagged in score_data.items():
                if criterion in error_counts and is_flagged: # Safely check if the key exists
                    error_counts[criterion] += 1
                    error_images[criterion].append(image_id)
    
    st.header("Error Distribution Summary")
    
    # "At Least One Error" metric
    images_with_any_error = sum(1 for score_data in scores.values() if any(score_data.values()))
    percentage_any_error = (images_with_any_error / total_scored) * 100 if total_scored > 0 else 0
    st.metric(label="Images with at least one error", value=f"{images_with_any_error} / {total_scored}", delta=f"{percentage_any_error:.1f}% of total", delta_color="inverse")
    
    st.subheader("Distribution per Criterion")
    df_counts = pd.DataFrame(list(error_counts.items()), columns=['Error Criterion', 'Count']).set_index('Error Criterion')
    st.bar_chart(df_counts)

    metric_cols = st.columns(len(SCORING_CRITERIA))
    for i, criterion in enumerate(SCORING_CRITERIA):
        count = error_counts[criterion]
        percentage = (count / total_scored) * 100 if total_scored > 0 else 0
        metric_cols[i].metric(label=criterion, value=count, help=f"{percentage:.1f}% of total scored images")
    
    st.divider()

    st.header("Browse Images by Error Group")
    c1, c2 = st.columns(2)
    c1.button("Show All Images", on_click=toggle_visibility, args=(None, True), use_container_width=True)
    c2.button("Hide All Images", on_click=toggle_visibility, args=(None, False), use_container_width=True)

    for criterion in SCORING_CRITERIA:
        is_visible = st.session_state.get('visibility', {}).get(criterion, False)
        
        with st.expander(f"{criterion} ({error_counts[criterion]} images)", expanded=is_visible):
            st.button("Toggle Visibility", key=f"btn_{criterion}", on_click=toggle_visibility, args=(criterion,))
            
            if is_visible:
                st.write(f"Displaying {len(error_images[criterion])} images flagged for '{criterion}':")
                for image_id in error_images[criterion]:
                    st.subheader(f"Image ID: {image_id}")
                    img_col1, img_col2, img_col3 = st.columns(3)
                    
                    paths = {
                        "flatlay": path_maps["flatlay"].get(image_id),
                        "model": path_maps["model"].get(image_id),
                        "mask": path_maps["mask"].get(image_id)
                    }
                    
                    img_col1.image(str(paths["flatlay"]) if paths["flatlay"] else MISSING_IMAGE_PLACEHOLDER, caption="Flat Lay", use_container_width=True)
                    img_col2.image(str(paths["model"]) if paths["model"] else MISSING_IMAGE_PLACEHOLDER, caption="On Model", use_container_width=True)
                    img_col3.image(str(paths["mask"]) if paths["mask"] else MISSING_IMAGE_PLACEHOLDER, caption="Overlaid Mask", use_container_width=True)
                    st.markdown("---")

elif scores is not None:
    st.error("The analysis file is missing the required 'base_data_path' in its metadata. Cannot display images.")

elif 'analysis_file_path' not in st.session_state or not st.session_state.analysis_file_path:
    st.info("Please go to the Scorer page to configure paths or provide the analysis file above.")