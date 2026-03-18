"""
Auto-Segmentation Engine — Core logic for unsupervised ML segment discovery.
Extracts 2-4 distinct personas from numeric and low-cardinality categorical data.
"""
import logging
import pandas as pd
import numpy as np

try:
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score
    from sklearn.preprocessing import RobustScaler
    from sklearn.impute import SimpleImputer
    from sklearn.decomposition import PCA
except ImportError:
    KMeans = None

logger = logging.getLogger('c2d.clustering')

def generate_clusters(df, schema):
    """
    Main entry point for generating data segments.
    Returns a dictionary structured for the frontend UI.
    """
    if KMeans is None:
        return {'error': 'Machine learning dependencies (scikit-learn) not installed.'}

    if len(df) < 50:
        return {'error': 'Dataset too small (< 50 rows). Segmentation requires more data for meaningful patterns.'}

    # 1. Feature Selection
    separated = schema.get('separated', {})
    numeric_cols = separated.get('numeric', [])
    categorical_cols = separated.get('categorical', [])
    columns_info = schema.get('columns', {})

    # Filter categorical: only those with low cardinality (< 10 unique) to avoid OHE explosion
    valid_cats = []
    for col in categorical_cols:
        info = columns_info.get(col, {})
        unique_count = info.get('unique_count', 999)
        if unique_count > 1 and unique_count <= 10:
            valid_cats.append(col)

    if len(numeric_cols) + len(valid_cats) < 2:
        return {'error': 'Not enough numeric or low-cardinality categorical features to perform clustering.'}

    # 2. DataFrame copy and Imputation
    work_df = df[numeric_cols + valid_cats].copy()

    # Impute numeric
    if numeric_cols:
        num_imputer = SimpleImputer(strategy='median')
        work_df[numeric_cols] = num_imputer.fit_transform(work_df[numeric_cols])

    # Impute categorical (if any)
    if valid_cats:
        cat_imputer = SimpleImputer(strategy='most_frequent')
        work_df[valid_cats] = cat_imputer.fit_transform(work_df[valid_cats])

    # 3. Encoding Categoricals (One-Hot)
    if valid_cats:
        work_df = pd.get_dummies(work_df, columns=valid_cats, drop_first=True)
        # Convert bool to int after strict dummy creation
        for col in work_df.columns:
            if work_df[col].dtype == bool:
                work_df[col] = work_df[col].astype(int)

    feature_names = work_df.columns.tolist()

    # 4. Outlier Mitigation / Scaling
    scaler = RobustScaler()
    scaled_data = scaler.fit_transform(work_df)

    # 5. Dimensionality Reduction (PCA) to smooth noise if high dimensions
    # Only reduce if we have many features (e.g., > 10 after OHE)
    use_pca = scaled_data.shape[1] > 10
    if use_pca:
        pca = PCA(n_components=min(10, scaled_data.shape[1]))
        model_input = pca.fit_transform(scaled_data)
    else:
        model_input = scaled_data

    # 6. Silhouette Evaluation (Choose right K)
    best_k = 2
    best_score = -1
    best_labels = None
    best_kmeans = None

    k_options = [2]
    if len(df) >= 200:
        k_options.extend([3, 4])

    # We do a quick search. If it homogeneously blurs, silhouette < 0.15 limit
    for k in k_options:
        kmeans = KMeans(n_clusters=k, random_state=42, n_init=10)
        labels = kmeans.fit_predict(model_input)
        
        # Silhouette requires more than 1 cluster and less than n_samples. 
        # Using subsampling because pairwise distances on 500k rows takes hours
        if len(set(labels)) > 1:
            score = silhouette_score(model_input, labels, sample_size=min(1000, len(model_input)), random_state=42)
            if score > best_score:
                best_score = score
                best_k = k
                best_labels = labels
                best_kmeans = kmeans

    # 7. Homogeneity Sanity Check
    if best_score < 0.10 and len(df) > 500:
        return {'error': 'No distinct segments found. The dataset population is highly homogeneous.'}

    # If it failed to cluster
    if best_labels is None:
        return {'error': 'Clustering failed to identify stable segments.'}

    # 8. Persona Extraction (Re-map to global means)
    df_with_clusters = df.copy()
    df_with_clusters['Cluster'] = best_labels

    global_means = work_df.mean()
    
    segments = []
    cluster_counts = df_with_clusters['Cluster'].value_counts()
    
    # We will build English-readable traits based on original feature values, not PCA components
    for cluster_id in range(best_k):
        count = cluster_counts.get(cluster_id, 0)
        pct = round((count / len(df)) * 100, 1)
        
        # Get individuals in this cluster
        cluster_data = work_df.loc[df_with_clusters['Cluster'] == cluster_id]
        cluster_means = cluster_data.mean()
        
        # Compare to global mean
        deviations = []
        for feat in feature_names:
            c_mean = cluster_means[feat]
            g_mean = global_means[feat]
            
            # If standard numeric feature (not OHE)
            if feat in numeric_cols:
                if g_mean != 0:
                    diff_pct = ((c_mean - g_mean) / abs(g_mean)) * 100
                    # Only highlight significant deviations (> 15%)
                    if abs(diff_pct) > 15:
                        direction = 'higher' if diff_pct > 0 else 'lower'
                        deviations.append({
                            'feature': feat,
                            'diff_pct': round(abs(diff_pct), 0),
                            'text': f"↓ {round(abs(diff_pct))}% {direction} {feat}" if direction == 'lower' else f"↑ {round(abs(diff_pct))}% {direction} {feat}",
                            'value': diff_pct
                        })
            # If OHE categorical feature (e.g. Gender_Male)
            else:
                diff_pct = (c_mean - g_mean) * 100 # Absolute percentage point diff
                if diff_pct > 20: # 20 percentage points higher likelihood
                    base_feat = feat.split('_')[0] if '_' in feat else feat
                    val_feat = feat.split('_')[1] if '_' in feat else feat
                    deviations.append({
                        'feature': feat,
                        'diff_pct': round(diff_pct, 0),
                        'text': f"⭐ High concentration of {val_feat}",
                        'value': diff_pct
                    })
        
        # Sort deviations by magnitude of difference
        deviations.sort(key=lambda x: abs(x['value']), reverse=True)
        top_traits = [d['text'] for d in deviations[:4]]
        
        if not top_traits:
            top_traits = ["Matches the global average profile closely"]
            
        segments.append({
            'id': int(cluster_id),
            'name': f"Segment {chr(65 + cluster_id)}",
            'count': int(count),
            'percentage': pct,
            'traits': top_traits,
            '_raw_means': cluster_means # temporary hold for scaling
        })

    # 9. Build Radar Chart Coordinates (Top 5 most variant features)
    # Find features with the highest variance across ANY cluster
    feature_variance = {}
    for feat in feature_names:
        if feat not in numeric_cols: continue # Only radar plot true numeric features
        max_diff = 0
        g_mean = global_means[feat]
        if g_mean == 0: continue
        
        for s in segments:
            c_mean = s['_raw_means'][feat]
            diff = abs((c_mean - g_mean) / g_mean)
            if diff > max_diff: max_diff = diff
        feature_variance[feat] = max_diff
        
    top_radar_features = sorted(feature_variance.keys(), key=lambda k: feature_variance[k], reverse=True)[:5]
    
    # Scale those 5 features from 0.1 to 1.0 for the radar chart (MinMax across the cluster centroids)
    radar_payload = {
        'labels': top_radar_features,
        'datasets': [{'label': 'Global Average', 'data': [0.5] * len(top_radar_features)}]
    }
    
    for s in segments:
        normalized_data = []
        for feat in top_radar_features:
            # Find min and max across all segments for this feature
            min_val = min(seg['_raw_means'][feat] for seg in segments)
            max_val = max(seg['_raw_means'][feat] for seg in segments)
            
            # Incorporate global mean into the min/max bounds
            min_val = min(min_val, global_means[feat])
            max_val = max(max_val, global_means[feat])
            
            val = s['_raw_means'][feat]
            
            if max_val == min_val:
                norm = 0.5
            else:
                # Scale 0.1 to 0.9 so it fits well on chart
                norm = 0.1 + ((val - min_val) / (max_val - min_val)) * 0.8
            normalized_data.append(round(norm, 2))
            
        radar_payload['datasets'].append({
            'label': s['name'],
            'data': normalized_data
        })
        
    # 10. Build 4-Quadrant Scatter Plot (PCA 2D Projection)
    # Reduce all dimensions down to 2 for a clean visual scatter plot
    pca_2d = PCA(n_components=2, random_state=42)
    coords_2d = pca_2d.fit_transform(model_input)
    
    # Extract feature weights to make the axes meaningful to humans
    # We find the feature names with the highest absolute weight for each axis
    # pca components correspond to pca.fit_transform(scaled_data), which mapped to `feature_names`
    pca_explain = PCA(n_components=2, random_state=42)
    pca_explain.fit(scaled_data) # Scaled data corresponds directly to feature_names
    
    pc1_top_idx = abs(pca_explain.components_[0]).argmax()
    pc2_top_idx = abs(pca_explain.components_[1]).argmax()
    
    x_axis_meaning = feature_names[pc1_top_idx]
    y_axis_meaning = feature_names[pc2_top_idx]
    
    # Translate ugly names to readable ones
    x_label = x_axis_meaning.replace('_', ' ').title()
    y_label = y_axis_meaning.replace('_', ' ').title()
    
    # Subsample to max 500 points so the browser doesn't lag rendering scatter dots
    sample_indices = np.random.choice(len(model_input), size=min(500, len(model_input)), replace=False)
    
    scatter_payload = {
        'x_label': f"Mathematical Variance primarily driven by {x_label}",
        'y_label': f"Vertical Variance primarily driven by {y_label}",
        'datasets': []
    }
    
    for s in segments:
        cluster_id = s['id']
        points = []
        for idx in sample_indices:
            if best_labels[idx] == cluster_id:
                points.append({
                    'x': round(float(coords_2d[idx, 0]), 2),
                    'y': round(float(coords_2d[idx, 1]), 2)
                })
        
        scatter_payload['datasets'].append({
            'label': s['name'],
            'data': points
        })

    for s in segments:
        del s['_raw_means'] # Clean up payload

    return {
        'success': True,
        'k_used': best_k,
        'silhouette_score': round(best_score, 3),
        'segments': segments,
        'radar_chart': radar_payload if top_radar_features else None,
        'scatter_plot': scatter_payload,
        'features_used': len(feature_names)
    }
