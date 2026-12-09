"""
classifier/ml_classifier.py — ML-Based Dark Web Page Classification
=====================================================================

Classifies dark web pages into 9 crime categories using traditional
Machine Learning models with TF-IDF text features.

Models Implemented:
    1. Random Forest (RF) — ensemble of decision trees, robust
    2. Support Vector Machine (SVM) — high accuracy on text classification
    3. Logistic Regression (LR) — fast, interpretable baseline
    4. Naive Bayes (NB) — strong text classifier, handles sparse data

Pipeline:
    Raw HTML → Preprocessor → TF-IDF Vectorization → Classifier → Category

Crime Categories (9):
    Drugs, Hacking, Fraud, Weapons, Counterfeit,
    Violence, Leaked Data, Other Illegal, Legitimate

Design Decisions:
    - TF-IDF with sublinear TF scaling (dampens high-frequency terms)
    - max_features=10000 to balance vocabulary coverage vs. noise
    - Multi-class classification with probability scores
    - Model comparison framework for selecting best performer
    - Keyword-based fallback when no training data is available
    - Models are trained on labeled data and serialized with joblib

Usage:
    from classifier.ml_classifier import MLClassifier
    clf = MLClassifier()
    clf.train(texts, labels)
    result = clf.predict("some page text")
"""

import sys
import os
import json
from datetime import datetime, timezone

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.ensemble import RandomForestClassifier
from sklearn.svm import LinearSVC
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import MultinomialNB
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.metrics import classification_report, accuracy_score
from sklearn.calibration import CalibratedClassifierCV
from sklearn.pipeline import Pipeline
import joblib

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import (
    CRIME_CATEGORIES, CATEGORY_KEYWORDS,
    ML_MODELS, setup_logging
)
from preprocessing.preprocessor import Preprocessor

logger = setup_logging("ml_classifier")


class MLClassifier:
    """
    Multi-model ML classifier for dark web page categorization.

    Supports training, evaluation, and prediction with four ML models.
    Uses TF-IDF text features and provides probability-calibrated outputs.

    Attributes:
        preprocessor: Preprocessor instance for text cleaning
        vectorizer: TF-IDF vectorizer
        models: Dict of trained model instances
        best_model_name: Name of the best-performing model
        is_trained: Whether models have been trained
    """

    def __init__(self, model_dir: str = None):
        """
        Initialize the ML classifier.

        Args:
            model_dir: Directory to save/load trained models
        """
        self.preprocessor = Preprocessor()
        self.vectorizer = TfidfVectorizer(
            max_features=10000,
            sublinear_tf=True,       # Apply sublinear TF scaling
            min_df=2,                 # Ignore very rare terms
            max_df=0.95,              # Ignore terms in >95% of documents
            ngram_range=(1, 2),       # Unigrams + bigrams
            strip_accents="unicode",
        )

        self.models: dict = {}
        self.best_model_name: str = "keyword_fallback"
        self.is_trained: bool = False
        self.model_dir = model_dir or os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "models"
        )
        self.training_report: dict = {}

    def _init_models(self) -> dict:
        """
        Initialize all ML model instances with hyperparameters from config.

        Returns:
            Dict of {model_name: model_instance}
        """
        models = {}

        # Random Forest
        rf_params = ML_MODELS.get("random_forest", {})
        models["random_forest"] = RandomForestClassifier(
            n_estimators=rf_params.get("n_estimators", 200),
            max_depth=rf_params.get("max_depth", None),
            min_samples_split=rf_params.get("min_samples_split", 5),
            random_state=42,
            n_jobs=-1,
        )

        # SVM (wrapped in CalibratedClassifierCV for probability estimates)
        svm_params = ML_MODELS.get("svm", {})
        base_svm = LinearSVC(
            C=svm_params.get("C", 1.0),
            max_iter=svm_params.get("max_iter", 5000),
            random_state=42,
        )
        models["svm"] = CalibratedClassifierCV(base_svm, cv=3)

        # Logistic Regression
        lr_params = ML_MODELS.get("logistic_regression", {})
        models["logistic_regression"] = LogisticRegression(
            C=lr_params.get("C", 1.0),
            max_iter=lr_params.get("max_iter", 1000),
            random_state=42,
            n_jobs=-1,
        )

        # Naive Bayes
        nb_params = ML_MODELS.get("naive_bayes", {})
        models["naive_bayes"] = MultinomialNB(
            alpha=nb_params.get("alpha", 0.1),
        )

        return models

    def train(self, texts: list[str], labels: list[str],
              test_size: float = 0.2) -> dict:
        """
        Train all models and select the best performer.

        Steps:
            1. Preprocess all texts
            2. TF-IDF vectorization
            3. Train/test split
            4. Train each model
            5. Evaluate on test set
            6. Select best model by accuracy

        Args:
            texts: List of raw text strings (HTML or plain text)
            labels: List of category labels (one per text)
            test_size: Fraction of data to use for testing

        Returns:
            Dict with training report (accuracies, best model, etc.)
        """
        logger.info(f"Training ML classifiers on {len(texts)} samples...")

        # Step 1: Preprocess
        logger.info("  Preprocessing texts...")
        clean_texts = [
            self.preprocessor.preprocess(t, is_html=True)
            for t in texts
        ]

        # Step 2: TF-IDF
        logger.info("  Building TF-IDF features...")
        X = self.vectorizer.fit_transform(clean_texts)
        logger.info(f"  TF-IDF matrix: {X.shape[0]} docs × {X.shape[1]} features")

        # Step 3: Train/Test split
        # Check if stratified split is possible (each class needs >= 2 samples)
        from collections import Counter
        label_counts = Counter(labels)
        min_count = min(label_counts.values())
        can_stratify = min_count >= 2 and len(labels) >= 10

        if can_stratify:
            X_train, X_test, y_train, y_test = train_test_split(
                X, labels, test_size=test_size, random_state=42, stratify=labels
            )
        elif len(labels) >= 6:
            # Enough data to split but not stratify
            X_train, X_test, y_train, y_test = train_test_split(
                X, labels, test_size=test_size, random_state=42
            )
        else:
            # Too few samples — train on all, no test set
            X_train, y_train = X, labels
            X_test, y_test = X, labels  # Evaluate on training data
            logger.info("  Dataset too small for split — training on all data")

        logger.info(
            f"  Split: {X_train.shape[0]} train, {X_test.shape[0]} test"
        )

        # Step 4 & 5: Train and evaluate each model
        self.models = self._init_models()
        results = {}
        best_accuracy = 0.0

        for name, model in self.models.items():
            logger.info(f"  Training {name}...")
            try:
                model.fit(X_train, y_train)
                y_pred = model.predict(X_test)
                accuracy = accuracy_score(y_test, y_pred)
                report = classification_report(
                    y_test, y_pred, output_dict=True, zero_division=0
                )

                results[name] = {
                    "accuracy": round(accuracy, 4),
                    "macro_f1": round(
                        report.get("macro avg", {}).get("f1-score", 0), 4
                    ),
                    "report": report,
                }
                logger.info(f"    {name}: accuracy={accuracy:.4f}")

                if accuracy > best_accuracy:
                    best_accuracy = accuracy
                    self.best_model_name = name

            except Exception as e:
                logger.error(f"    {name} training failed: {e}")
                results[name] = {"accuracy": 0, "error": str(e)}

        # Step 6: Mark as trained
        self.is_trained = True
        self.training_report = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "total_samples": len(texts),
            "num_categories": len(set(labels)),
            "tfidf_features": X.shape[1],
            "best_model": self.best_model_name,
            "best_accuracy": best_accuracy,
            "model_results": results,
        }

        logger.info(f"  Best model: {self.best_model_name} "
                     f"(accuracy={best_accuracy:.4f})")

        return self.training_report

    def predict(self, text: str, model_name: str = None) -> dict:
        """
        Classify a single text into one of 9 crime categories.

        Args:
            text: Raw HTML or plain text to classify
            model_name: Specific model to use (default: best model)

        Returns:
            Dict with:
                - category: Predicted crime category
                - confidence: Prediction confidence (0-1)
                - model: Model name used
                - probabilities: Per-class probabilities (if available)
        """
        # If not trained, use keyword fallback
        if not self.is_trained:
            return self._keyword_classify(text)

        model_name = model_name or self.best_model_name
        model = self.models.get(model_name)

        if model is None:
            logger.warning(f"Model '{model_name}' not found, using keyword fallback")
            return self._keyword_classify(text)

        # Preprocess
        clean_text = self.preprocessor.preprocess(text, is_html=True)

        # Vectorize
        X = self.vectorizer.transform([clean_text])

        # Predict
        category = model.predict(X)[0]

        # Get probabilities if available
        probabilities = {}
        confidence = 0.0
        if hasattr(model, "predict_proba"):
            probs = model.predict_proba(X)[0]
            classes = model.classes_
            probabilities = {
                cls: round(float(prob), 4)
                for cls, prob in zip(classes, probs)
            }
            confidence = float(max(probs))
        else:
            confidence = 0.8  # Default for models without predict_proba

        return {
            "category": category,
            "confidence": round(confidence, 4),
            "model": model_name,
            "probabilities": probabilities,
        }

    def predict_batch(self, texts: list[str],
                       model_name: str = None) -> list[dict]:
        """
        Classify multiple texts.

        Args:
            texts: List of raw HTML or plain text strings
            model_name: Specific model to use

        Returns:
            List of prediction dicts
        """
        return [self.predict(t, model_name) for t in texts]

    def _keyword_classify(self, text: str) -> dict:
        """
        Fallback classifier using keyword matching.

        When no trained model is available, we classify based on
        keyword density per category. This uses the CATEGORY_KEYWORDS
        dict from config.py.

        Args:
            text: Raw text to classify

        Returns:
            Classification result dict
        """
        clean_text = self.preprocessor.preprocess(text, is_html=True).lower()
        tokens = set(clean_text.split())

        scores = {}
        for category, keywords in CATEGORY_KEYWORDS.items():
            score = sum(1 for kw in keywords if kw.lower() in clean_text)
            # Also check for multi-word keywords
            for kw in keywords:
                if " " in kw and kw.lower() in clean_text:
                    score += 1
            scores[category] = score

        total = sum(scores.values())
        if total == 0:
            return {
                "category": "Other Illegal",
                "confidence": 0.1,
                "model": "keyword_fallback",
                "probabilities": {cat: 0.0 for cat in CRIME_CATEGORIES},
            }

        # Normalize scores to probabilities
        probabilities = {
            cat: round(score / total, 4) if total > 0 else 0.0
            for cat, score in scores.items()
        }

        best_category = max(scores, key=scores.get)
        confidence = scores[best_category] / total if total > 0 else 0.0

        return {
            "category": best_category,
            "confidence": round(confidence, 4),
            "model": "keyword_fallback",
            "probabilities": probabilities,
        }

    def save_models(self, directory: str = None) -> str:
        """
        Save trained models and vectorizer to disk.

        Args:
            directory: Output directory (default: self.model_dir)

        Returns:
            Path to saved model directory
        """
        save_dir = directory or self.model_dir
        os.makedirs(save_dir, exist_ok=True)

        # Save vectorizer
        joblib.dump(
            self.vectorizer,
            os.path.join(save_dir, "tfidf_vectorizer.joblib")
        )

        # Save each model
        for name, model in self.models.items():
            joblib.dump(
                model,
                os.path.join(save_dir, f"{name}.joblib")
            )

        # Save metadata
        metadata = {
            "best_model": self.best_model_name,
            "training_report": self.training_report,
            "saved_at": datetime.now(timezone.utc).isoformat(),
        }
        with open(os.path.join(save_dir, "metadata.json"), "w") as f:
            json.dump(metadata, f, indent=2)

        logger.info(f"Models saved to {save_dir}")
        return save_dir

    def load_models(self, directory: str = None) -> bool:
        """
        Load trained models from disk.

        Args:
            directory: Directory containing saved models

        Returns:
            True if loaded successfully
        """
        load_dir = directory or self.model_dir

        try:
            # Load vectorizer
            self.vectorizer = joblib.load(
                os.path.join(load_dir, "tfidf_vectorizer.joblib")
            )

            # Load metadata
            with open(os.path.join(load_dir, "metadata.json")) as f:
                metadata = json.load(f)

            self.best_model_name = metadata["best_model"]
            self.training_report = metadata.get("training_report", {})

            # Load models
            self.models = {}
            model_files = [
                f for f in os.listdir(load_dir)
                if f.endswith(".joblib") and f != "tfidf_vectorizer.joblib"
            ]
            for mf in model_files:
                name = mf.replace(".joblib", "")
                self.models[name] = joblib.load(
                    os.path.join(load_dir, mf)
                )

            self.is_trained = True
            logger.info(f"Models loaded from {load_dir}")
            return True

        except Exception as e:
            logger.error(f"Failed to load models from {load_dir}: {e}")
            return False

    def evaluate_cross_validation(self, texts: list[str],
                                    labels: list[str],
                                    cv: int = 5) -> dict:
        """
        Run k-fold cross-validation on all models.

        Args:
            texts: List of texts
            labels: List of labels
            cv: Number of folds

        Returns:
            Dict of {model_name: {mean_accuracy, std_accuracy}}
        """
        clean_texts = [
            self.preprocessor.preprocess(t, is_html=True)
            for t in texts
        ]
        X = self.vectorizer.fit_transform(clean_texts)

        models = self._init_models()
        results = {}

        for name, model in models.items():
            try:
                scores = cross_val_score(
                    model, X, labels, cv=cv, scoring="accuracy"
                )
                results[name] = {
                    "mean_accuracy": round(float(scores.mean()), 4),
                    "std_accuracy": round(float(scores.std()), 4),
                    "fold_scores": [round(float(s), 4) for s in scores],
                }
                logger.info(
                    f"  {name}: {scores.mean():.4f} ± {scores.std():.4f}"
                )
            except Exception as e:
                results[name] = {"error": str(e)}
                logger.error(f"  {name} CV failed: {e}")

        return results


# =============================================================================
# MODULE TEST
# =============================================================================
if __name__ == "__main__":
    print("Testing MLClassifier...")
    clf = MLClassifier()

    # Test keyword fallback (no training data)
    test_text = """
    <html><body>
    <h1>Premium Cannabis Store</h1>
    <p>Buy marijuana, cocaine, MDMA, and LSD. Best quality drugs
    shipped worldwide. Discreet packaging guaranteed.</p>
    </body></html>
    """

    result = clf._keyword_classify(test_text)
    print(f"  Keyword classification: {result['category']} "
          f"(confidence={result['confidence']:.2f})")

    # Test predict (falls back to keyword)
    result = clf.predict(test_text)
    print(f"  Predict result: {result['category']} via {result['model']}")

    print("  MLClassifier OK!")
