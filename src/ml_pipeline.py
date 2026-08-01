"""End-to-end ML pipeline: load data, split, train, evaluate."""

from sklearn.datasets import load_iris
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


if __name__ == "__main__":
    run_pipeline()
