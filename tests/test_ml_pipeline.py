"""Tests for the ML pipeline."""

import numpy as np

from src.ml_pipeline import (
    compare_models,
    evaluate_model,
    load_data,
    run_pipeline,
    split_data,
    train_model,
    train_random_forest,
)


def test_load_data():
    X, y = load_data()
    assert X.shape == (150, 4)
    assert y.shape == (150,)


def test_split_data():
    X, y = load_data()
    X_train, X_test, y_train, y_test = split_data(X, y)
    assert X_train.shape[0] == 120
    assert X_test.shape[0] == 30
    assert X_train.shape[1] == 4
    assert X_test.shape[1] == 4
    assert y_train.shape[0] == 120
    assert y_test.shape[0] == 30


def test_train_model():
    X, y = load_data()
    X_train, X_test, y_train, y_test = split_data(X, y)
    model = train_model(X_train, y_train)
    assert model is not None
    assert hasattr(model, "predict")


def test_evaluate_model():
    X, y = load_data()
    X_train, X_test, y_train, y_test = split_data(X, y)
    model = train_model(X_train, y_train)
    accuracy, cm = evaluate_model(model, X_test, y_test)

    assert 0.0 <= accuracy <= 1.0
    assert cm.shape == (3, 3)  # 3 classes in Iris


def test_run_pipeline_no_error():
    """The full pipeline should run end-to-end without raising."""
    accuracy, cm = run_pipeline()
    assert isinstance(accuracy, (float, np.floating))
    assert cm.shape == (3, 3)


def test_train_random_forest():
    X, y = load_data()
    X_train, X_test, y_train, y_test = split_data(X, y)
    model = train_random_forest(X_train, y_train)
    assert model is not None
    assert hasattr(model, "predict")


def test_compare_models():
    tree_acc, forest_acc = compare_models()
    assert 0.0 <= tree_acc <= 1.0
    assert 0.0 <= forest_acc <= 1.0
