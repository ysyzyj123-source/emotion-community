"""回复友善度 BERT 模型（ReplyBert）：双头回归。

结构：
  [CLS]向量 h
    ├── 攻击值头 aggression_head：回归 0~1（越高越有攻击性）
    └── 阳光值头 sunshine_head：回归 0~1（越高越友善）

从 bert-base-chinese 微调，与发帖的 MultiTaskBert 完全独立。
"""
import torch
import torch.nn as nn
from transformers import BertModel, BertPreTrainedModel


class ReplyBert(BertPreTrainedModel):
    def __init__(self, config):
        super().__init__(config)
        self.bert = BertModel(config)
        self.aggression_head = nn.Linear(config.hidden_size, 1)  # 攻击值 0~1
        self.sunshine_head = nn.Linear(config.hidden_size, 1)    # 阳光值 0~1
        self.dropout = nn.Dropout(config.hidden_dropout_prob)
        self.post_init()

    def forward(self, input_ids, attention_mask=None, token_type_ids=None,
                aggression_labels=None, sunshine_labels=None, sample_weight=None):
        outputs = self.bert(input_ids, attention_mask=attention_mask,
                            token_type_ids=token_type_ids)
        pooled = outputs[1]  # [CLS]
        pooled = self.dropout(pooled)

        aggression = torch.sigmoid(self.aggression_head(pooled)).squeeze(-1)  # 0~1
        sunshine = torch.sigmoid(self.sunshine_head(pooled)).squeeze(-1)      # 0~1

        loss = None
        if aggression_labels is not None and sunshine_labels is not None:
            errors = ((aggression - aggression_labels.float()).square()
                      + (sunshine - sunshine_labels.float()).square())
            # 使用全训练集均值归一化后的权重，纯模板批次也会被降权。
            loss = errors.mean() if sample_weight is None else (errors * sample_weight.float()).mean()
            return {"loss": loss, "aggression": aggression, "sunshine": sunshine}
        return {"aggression": aggression, "sunshine": sunshine}
