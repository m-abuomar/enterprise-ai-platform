"""End-to-end ML pipeline: load data, split, train, evaluate."""

from sklearn.datasets import load_iris
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier


def load_data():
    """Load the Iris dataset."""
    return load_iris(return_X_y=True)


def split_data(X, y, test_size=0.2, random_state=42):
    """Split data into train/test sets."""
    return train_test_split(X, y, test_size=test_size, random_state=random_state)


def train_model(X_train, y_train, random_state=42):
    """Train a DecisionTreeClassifier."""
    model = DecisionTreeClassifier(random_state=random_state)
    model.fit(X_train, y_train)
    return model


def train_random_forest(X_train, y_train, random_state=42):
    """Train a RandomForestClassifier for comparison against the Decision Tree."""
    model = RandomForestClassifier(n_estimators=100, random_state=random_state)
    model.fit(X_train, y_train)
    return model


def evaluate_model(model, X_test, y_test):
    """Evaluate the model, returning accuracy and confusion matrix."""
    predictions = model.predict(X_test)
    accuracy = accuracy_score(y_test, predictions)
    cm = confusion_matrix(y_test, predictions)
    return accuracy, cm


def run_pipeline():
    """Run the full pipeline end-to-end and print results."""
    X, y = load_data()
    X_train, X_test, y_train, y_test = split_data(X, y)
    model = train_model(X_train, y_train)
    accuracy, cm = evaluate_model(model, X_test, y_test)

    print(f"Accuracy: {accuracy:.2%}")
    print("Confusion Matrix:")
    print(cm)

    return accuracy, cm


def compare_models():
    """Compare Decision Tree vs Random Forest accuracy on the same train/test split.

    Random Forest is an ensemble of many decision trees voting together —
    a natural next step from a single Decision Tree. On a small, easy
    dataset like Iris, don't expect a dramatic accuracy gap; the value
    here is in the comparison process itself, not necessarily the numbers.
    """
    X, y = load_data()
    X_train, X_test, y_train, y_test = split_data(X, y)

    tree_model = train_model(X_train, y_train)
    tree_acc, tree_cm = evaluate_model(tree_model, X_test, y_test)

    forest_model = train_random_forest(X_train, y_train)
    forest_acc, forest_cm = evaluate_model(forest_model, X_test, y_test)

    print(f"Decision Tree accuracy: {tree_acc:.2%}")
    print(f"Random Forest accuracy: {forest_acc:.2%}")

    return tree_acc, forest_acc


if __name__ == "__main__":
    run_pipeline()
    print()
    compare_models()
