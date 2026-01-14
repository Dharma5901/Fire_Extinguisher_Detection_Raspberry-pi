import warnings
warnings.filterwarnings('ignore', category=DeprecationWarning)
warnings.filterwarnings('ignore', category=UserWarning)

#import onnxruntime as ort
import datetime
import time
import os
import subprocess
import cv2
from utils import  get_infer_data, compare


class FireExtinguisherDetector_onxx: 
    def __init__(self, config_file,logger):
        try:
            self.logger = logger
            self.config = config_file

            if not self.config['MODEL_PATH'].endswith('.onnx'):
                self.logger.error('Non-ONNX model has been passed.')
                raise ValueError('Only ONNX models are accepted.')

            self.session = ort.InferenceSession(self.config['MODEL_PATH'])

            self.input_name = self.session.get_inputs()[0].name
            self.output_name = self.session.get_outputs()[0].name

            self.logger.info('ONNX Inference Runtime has been initialized.')

        except Exception as e:
            self.logger.error(f'Problem occurred while initializing the FireExtinguisherDetector class: {e}')
            raise

    def inference_old(self, x):
        try:
            X = get_infer_data(x=x)
            pred = self.session.run([self.output_name], {self.input_name: X})
            extinguisher_status = bool(pred[0][0] > 0.4)
            compare_result,ngz= compare(img=x, 
                                        ref_path=self.config['REF_FRAME_PATH'],
                                        x_center=self.config['BBOX']['x'],
                                        y_center=self.config['BBOX']['y'],
                                        height=self.config['BBOX']['h'],
                                        width=self.config['BBOX']['w'])
            
            return {
                'timestamp': str(datetime.datetime.now()),
                'device_id': self.config.get('DEVICE_ID', 1),
                'extinguisher_status': extinguisher_status,
                'obstruction_status': compare_result }

        except Exception as e:
            self.logger.error(f'Problem occurred during inference: {e}')
            return None

    def inference(self, x):
        try:
            X = get_infer_data(x=x)
            pred = self.session.run([self.output_name], {self.input_name: X})
            score = float(pred[0][0])
            extinguisher_status = bool(score > 0.2)
            print(extinguisher_status)
            # compare_result,ngz= compare(img=x, 
            #                             ref_path=self.config['REF_FRAME_PATH'],
            #                             x_center=self.config['BBOX']['x'],
            #                             y_center=self.config['BBOX']['y'],
            #                             height=self.config['BBOX']['h'],
            #                             width=self.config['BBOX']['w'])

            return {
                'timestamp': str(datetime.datetime.now()),
                'device_id': self.config.get('DEVICE_ID', 1),
                'extinguisher_status': extinguisher_status}
                #'obstruction_status': compare_result }

        except Exception as e:
            self.logger.error(f'Problem occurred during inference: {e}')
            return None
            
            
            
class FireExtinguisherDetector:
    def __init__(self, config_file, logger):
        try:
            self.logger = logger
            self.config = config_file

            if not self.config['MODEL_PATH'].endswith('.tflite'):
                self.logger.error('Non-TFLite model has been passed.')
                raise ValueError('Only TFLite models are accepted.')

            self.interpreter = tf.lite.Interpreter(model_path=self.config['MODEL_PATH'])
            self.interpreter.allocate_tensors()
            self.input_details = self.interpreter.get_input_details()
            self.output_details = self.interpreter.get_output_details()
            self.input_dtype = self.input_details[0]['dtype']
            self.input_shape = self.input_details[0]['shape']

            self.logger.info('TFLite Interpreter has been initialized.')

        except Exception as e:
            self.logger.error(f'Problem occurred while initializing the FireExtinguisherDetector class: {e}')
            raise

    def inference(self, x):
        try:
            # Preprocess input (assumed your get_infer_data handles resizing, normalizing, dtype matching)
            X = get_infer_data(x=x, target_shape=self.input_shape[1:3], dtype=self.input_dtype)
            
            self.interpreter.set_tensor(self.input_details[0]['index'], X)
            self.interpreter.invoke()
            pred = self.interpreter.get_tensor(self.output_details[0]['index'])[0]

            score = float(pred[0]) if isinstance(pred, np.ndarray) else float(pred)
            extinguisher_status = bool(score > 0.4)

            print(f'Extinguisher status: {extinguisher_status}, score: {score}')

            return {
                'timestamp': str(datetime.datetime.now()),
                'device_id': self.config.get('DEVICE_ID', 1),
                'extinguisher_status': extinguisher_status
            }

        except Exception as e:
            self.logger.error(f'Problem occurred during inference: {e}')
            return None
