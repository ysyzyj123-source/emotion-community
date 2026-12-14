"""多任务 BERT 情感分析模型（大模型式结构：共享编码器 + 三任务头）。

结构：
  [CLS]向量 h
    ├── 任务头1：情感倾向分类（0负/1正/2中性）  num_labels=3
    ├── 任务头2：紧急程度分类（0正常/1关注/2紧急） num_labels=3
    └── 任务头3：情感分值回归（-10~+10）  output=1

三个头共享 BERT 编码层，符合任务书"多任务联合训练、共享编码层"。
"""
import torch
import torch.nn as nn
from transformers import BertModel, BertPreTrainedModel


class MultiTaskBert(BertPreTrainedModel):
    def __init__(self, config):
        super().__init__(config)
        self.bert = BertModel(config)
        config.num_labels = 3  # 情感 & 紧急都三分类
        self.sentiment_head = nn.Linear(config.hidden_size, 3)   # 情感倾向
        self.emergency_head = nn.Linear(config.hidden_size, 3)   # 紧急程度
        self.valence_head = nn.Linear(config.hidden_size, 1)     # 情感分值回归
        self.dropout = nn.Dropout(config.hidden_dropout_prob)
        self.post_init()

    def forward(self, input_ids, attention_mask=None, token_type_ids=None,
                labels=None, emergency_labels=None, valence_labels=None,
                emergency_loss_mask=None, valence_loss_mask=None,
                w_sent=1.0, w_emg=1.0, w_val=0.5):
        outputs = self.bert(input_ids, attention_mask=attention_mask,
                            token_type_ids=token_type_ids)
        pooled = outputs[1]  # [CLS]
        pooled = self.dropout(pooled)

        sentiment_logits = self.sentiment_head(pooled)
        emergency_logits = self.emergency_head(pooled)
        valence = self.valence_head(pooled).squeeze(-1)

        loss = None
        if labels is not None and emergency_labels is not None and valence_labels is not None:
            loss_fct = nn.CrossEntropyLoss()
            loss_s = loss_fct(sentiment_logits, labels)
            # 紧急分类：类别权重缓解不均衡（正常>关注>紧急）
            emg_weights = torch.tensor([1.0, 2.5, 4.0], device=sentiment_logits.device)
            # emergency_loss_mask: mask=0 的样本不计算 emergency loss（sentiment hard 数据只修 sentiment）
            if emergency_loss_mask is not None:
                loss_e_none = nn.CrossEntropyLoss(weight=emg_weights, reduction="none")(
                    emergency_logits, emergency_labels)
                mask = emergency_loss_mask.float()
                if mask.sum() > 0:
                    loss_e = (loss_e_none * mask).sum() / mask.sum()
                else:
                    loss_e = torch.tensor(0.0, device=emergency_logits.device)
            else:
                loss_e = nn.CrossEntropyLoss(weight=emg_weights)(emergency_logits, emergency_labels)
            errors = (valence - valence_labels.float()).square()
            if valence_loss_mask is None:
                loss_v = errors.mean()
            else:
                valid = valence_loss_mask.float()
                loss_v = (errors * valid).sum() / valid.sum().clamp_min(1)
            # 多任务加权（权重可配置）
            loss = w_sent * loss_s + w_emg * loss_e + w_val * loss_v
            return {"loss": loss, "sentiment_logits": sentiment_logits,
                    "emergency_logits": emergency_logits, "valence": valence}
        return {"sentiment_logits": sentiment_logits,
                "emergency_logits": emergency_logits, "valence": valence}
