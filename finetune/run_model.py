import os
import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification

MODEL_PATH = os.path.dirname(os.path.abspath(__file__))

tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH)
model = AutoModelForSequenceClassification.from_pretrained(MODEL_PATH)

def detect_department(text):
    inputs = tokenizer(text, return_tensors="pt", truncation=True, padding=True)
    inputs = {k: v for k, v in inputs.items() if k != "token_type_ids"}
    outputs = model(**inputs)
    pred_id = torch.argmax(outputs.logits, dim=1).item()
    return model.config.id2label[pred_id]

# interactive testing
while True:
    complaint = input("\nEnter complaint (type exit to stop): ")
    if complaint.lower() == "exit":
        break
    print("➡ Department:", detect_department(complaint))