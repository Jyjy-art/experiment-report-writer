---
name: experiment-report-writer
description: "将学生实验的原始数据、实验指导书和观察记录整理为实验报告草稿，并生成图表、图注、统计解读、数据质量检查和常见错误提醒。用于实验完成后需要报告排版或结果分析的任务；不替代教师指定的评分标准，也不用于伪造缺失数据。"
---

# 实验报告助手

把已完成实验的数据和记录转成可核查的报告草稿。优先保留原始证据，所有数值、统计量、图注和结论都应能追溯到数据或用户提供的实验材料。

## 开始前

读取用户提供的实验指导书、评分要求、原始数据和记录。只询问会实质影响结果的缺失项，例如实验名称、变量单位、分组含义或统计设计。能从材料可靠推断时直接工作，并在报告中写明采用的假设。

如果用户只给了一份数据表，先判断表结构：

- 宽表：每行一个学生或一次实验，不同处理组位于不同列。
- 长表：每行一个观测值，使用“组别”“处理”“时间”等列区分条件。
- 配对数据：应能通过学生编号、样本编号等键建立配对关系。

不要擅自交换宽长表结构。不要删除缺失值、离群值或不合常理的数据；在报告中标记并说明处理方式。

## 工作流

1. **建立数据字典。** 列出每一列的含义、单位、变量类型、组别、重复次数和配对键。区分自变量、因变量和控制变量。
2. **先做质量审计。** 检查空值、重复行、无法解析的数值、单位混用、采样次数不一致、超出仪器量程和离群值。保留审计记录。
3. **分析。** 有表格数据时，运行 `scripts/analyze_experiment.py`。查看生成的 `analysis_summary.json` 和图表，再决定需要补充哪些统计检验。不要仅凭脚本自动选择就宣称实验设计满足检验前提。
4. **规划报告。** 参照 `assets/experiment-report-template.md` 和 [references/report-writing.md](references/report-writing.md) 组织各节。结果段先写事实，再写统计，再写有限的解释。
5. **生成图表和图注。** 优先使用脚本输出；调整图形时必须保留个体观测、误差线含义、样本量和单位。图注按 [references/report-writing.md](references/report-writing.md) 的格式撰写。
6. **解释统计。** 阅读 [references/statistics-guide.md](references/statistics-guide.md)，按实际设计报告检验、统计量、自由度、p 值和效应量。没有执行或无法确认的检验不得补写。
7. **质量复核。** 逐项检查 [references/error-checklist.md](references/error-checklist.md)。核对正文、表格、图和摘要中的数值是否一致，并检查结论是否越过数据支持范围。
8. **交付。** 默认生成可编辑的 `实验报告.docx`、`figures/`、`analysis_summary.json`、`data_audit.csv` 和 `quality_check.md`。若用户只需要内容，先交付 Markdown 草稿。

## 写作规则

结果部分回答“观察到了什么”，讨论部分才解释“为什么”。不要把 p 值当作假设为真的概率，不要用“证明”“完全一致”或“显著优于”替代统计结果。相关关系不得自动改写为因果关系。

每个结果段至少交代测量对象、条件、样本量、主要数值和单位。若执行了统计检验，还要报告检验名称、统计量、自由度和 p 值；适用时报告效应量或置信区间。没有单位或统计依据时明确写“材料未提供”。

图题放在图下方，表题放在表上方。图注应包含自变量、因变量、条件、样本量和误差线定义。图形不要只改变颜色，不添加没有数据支持的拟合线或趋势箭头。

## 组装 DOCX

使用 `scripts/build_report.py` 将结构化内容写入模板：

```bash
python scripts/build_report.py \
  --template assets/experiment-report-template.docx \
  --plan report_plan.json \
  --output 实验报告.docx
```

`report_plan.json` 至少包含：

```json
{
  "metadata": {
    "title": "实验名称",
    "student_name": "姓名",
    "student_id": "学号",
    "course": "课程",
    "group": "组别",
    "date": "日期",
    "instructor": "指导教师"
  },
  "sections": [
    {
      "title": "结果",
      "paragraphs": ["带单位和统计量的结果段"],
      "figures": [
        {"path": "figures/example.png", "caption": "图 1 ..."}
      ],
      "tables": [
        {
          "title": "表 1 ...",
          "headers": ["组别", "n", "均值", "标准差"],
          "rows": [["对照组", "10", "1.20", "0.15"]]
        }
      ]
    }
  ]
}
```

构建后检查未替换占位符、图表编号、分页和表格宽度。发现生成文件不完整时，修复计划文件后重新构建，不要手工拼接来掩盖缺失内容。

## 资源

- [references/report-writing.md](references/report-writing.md)：报告结构、结果段句式、图注和摘要写法。
- [references/statistics-guide.md](references/statistics-guide.md)：检验选择、报告格式、效应量和解释边界。
- [references/error-checklist.md](references/error-checklist.md)：提交前必须排查的常见错误。
- `assets/experiment-report-template.md`：可复用报告骨架。
- `assets/experiment-report-template.docx`：带样式的 Word 模板。
- `scripts/analyze_experiment.py`：数据审计、描述统计、检验和图表生成。
- `scripts/build_report.py`：按 JSON 计划组装 Word 报告。
