from pathlib import Path
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

class LocalRanker:
    def __init__(self, directory):
        directory=Path(directory)
        self.tokenizer=Tokenizer.from_file(str(directory/'tokenizer.json'))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding()
        options=ort.SessionOptions();options.intra_op_num_threads=2
        self.session=ort.InferenceSession(str(directory/'model_quantized.onnx'),sess_options=options,providers=['CPUExecutionProvider'])
        self.inputs={x.name for x in self.session.get_inputs()}
    def embed(self,texts):
        encoded=self.tokenizer.encode_batch(texts)
        ids=np.array([x.ids for x in encoded],dtype=np.int64)
        mask=np.array([x.attention_mask for x in encoded],dtype=np.int64)
        types=np.array([x.type_ids for x in encoded],dtype=np.int64)
        feed={k:v for k,v in {'input_ids':ids,'attention_mask':mask,'token_type_ids':types}.items() if k in self.inputs}
        output=self.session.run(None,feed)[0]
        vectors=(output*mask[:,:,None]).sum(axis=1)/np.maximum(mask.sum(axis=1)[:,None],1)
        return vectors/np.maximum(np.linalg.norm(vectors,axis=1,keepdims=True),1e-12)
    def __call__(self,text,units):
        vectors=self.embed([text]+[u['name']+': '+u['text'] for u in units])
        scores=vectors[1:]@vectors[0]
        order=np.argsort(-scores)
        ranking=[{'unit':units[i]['name'],'score':round(float(scores[i]),4)} for i in order]
        margin=ranking[0]['score']-ranking[1]['score']
        decision='candidate' if ranking[0]['score']>=0.30 and margin>=0.06 else 'abstain'
        return {'model':'Xenova/all-MiniLM-L6-v2 · quantized ONNX · CPU','decision':decision,'ranking':ranking,'margin':round(margin,4),'thresholds':{'minimum_score':0.30,'minimum_margin':0.06},'notice':'Cosine similarity is not a calibrated probability. Human unit confirmation is always required. Input truncated to 256 model tokens.'}
