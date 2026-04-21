import os
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"

import warnings
warnings.filterwarnings("ignore")
from fastapi import FastAPI, File, UploadFile
import numpy as np
import cv2
import tensorflow as tf
import logging
tf.get_logger().setLevel(logging.ERROR)
from tensorflow.keras.models import load_model
import io
from tensorflow.keras.layers import Layer
from tensorflow.keras.saving import register_keras_serializable
from tensorflow.keras.layers import (
    GlobalAveragePooling2D, Dense, Dropout, Conv1D, Reshape, Multiply, Activation
)
from tensorflow.keras.applications.mobilenet_v3 import preprocess_input

app = FastAPI()

from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Or restrict to your React app URL
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@register_keras_serializable()
class ECABlock(tf.keras.layers.Layer):
    def __init__(self, gamma=2, b=1, **kwargs):
        super(ECABlock, self).__init__(**kwargs)
        self.gamma = gamma
        self.b = b

    def build(self, input_shape):
        channels = input_shape[-1]
        t = int(abs((np.log2(channels) + self.b) / self.gamma))
        k = t if t % 2 else t + 1
        self.avg_pool = GlobalAveragePooling2D()
        self.reshape = Reshape((-1, 1))
        self.conv1d = Conv1D(1, kernel_size=k, padding='same', use_bias=False)
        self.sigmoid = Activation('sigmoid')
        self.reshape_back = Reshape((1, 1, channels))
        self.multiply = Multiply()

    def call(self, inputs):
        y = self.avg_pool(inputs)
        y = self.reshape(y)
        y = self.conv1d(y)
        y = self.sigmoid(y)
        y = tf.transpose(y, [0, 2, 1])
        y = self.reshape_back(y)
        return self.multiply([inputs, y])


model_path = "model/mobilenetv3_eca_optimized_HPM_with_GBlur_v3.keras"
model = tf.keras.models.load_model(model_path, custom_objects={'ECABlock': ECABlock})


CLASS_NAMES = ['Bacterial Spot', 'Early Blight', 'Healthy', 'Late Blight', 'Leaf Mold', 'Mosaic Virus', 'Septoria Leaf Spot', 'Target Spot' ,'Two Spotted Spider Mite', 'Yellow Leaf Curl Virus']

@app.get("/")
def home():
    return {"message": "Tomato Leaf Disease Prediction API"}

@app.post("/predict")
async def predict(file: UploadFile = File(...)):
    # Read file as bytes
    image_bytes = await file.read()

    # Convert bytes data to numpy array for OpenCV
    nparr = np.frombuffer(image_bytes, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

    # Preprocess image for model
    img = cv2.resize(img, (224, 224)) # Resize to model input
    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB) # Convert BGR to RGB
    img = preprocess_input(img.astype(np.float32))
    img = np.expand_dims(img, axis=0)

    # Make prediction
    prediction = model.predict(img)
    predicted_class = CLASS_NAMES[np.argmax(prediction)]
    confidence = round(100 * np.max(prediction), 2)

    return {
        "class": predicted_class,
        "confidence": f"{confidence}%"
    }
