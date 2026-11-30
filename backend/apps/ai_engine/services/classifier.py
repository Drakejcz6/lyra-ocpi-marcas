from django.conf import settings
from transformers import AutoTokenizer, AutoModelForSequenceClassification


class DistinctivenessClassifier:
    def __init__(self):
        # Usamos la ruta local configurada en settings
        model_path = settings.BERT_MODEL_PATH

        self.tokenizer = AutoTokenizer.from_pretrained(model_path)
        # Nota: AutoModelForSequenceClassification es para cuando ya lo hayas fine-tuneado para clasificar
        self.model = AutoModelForSequenceClassification.from_pretrained(model_path)

    def predict(self, text: str):
        # lógica de predicción...
        pass
