# 新闻情绪叙事人工标注说明

感谢你参与本研究的人工标注任务。

在开始标注前，请确认你已阅读并同意本研究的 Informed Consent Form（知情同意书）。

请阅读这份说明，并根据分配给你的材料，完成四类阅读判断。

## 我们研究什么

本研究关注新闻叙事中的情绪策略。

哪怕在已知信息相近的情况下，同一个事件可以有不同的呈现方式。例如，报道一次地震时，有的文章着重描写现场和具体人物的经历，有的主要介绍伤亡数字、救援安排和机构回应；同一篇文章也可能先呈现紧张的现场，再转入平静的信息介绍。这些选择会影响文章的情绪表达和读者的阅读体验。

事件事实本身会影响新闻的情绪基调，但本研究主要关注这些事实如何被叙述。因此，请按照本说明的判断标准，结合文字具体怎样叙述、描写和引用信息进行判断，避免仅凭“这是灾难新闻”或“这是体育新闻”就决定答案。

我们的 Benchmark（评测框架）从两个方面考察人类与大语言模型生成新闻的情绪叙述：

| 观察角度 | 关注什么 |
| --- | --- |
| 情绪在文章中的展开 | 不同片段表达什么情绪，情绪的性质和激活程度如何变化，以及高唤醒片段出现在什么位置 |
| 读者与事件的距离 | 文章如何呈现人物、场景、时间和事件意义，让读者接近具体经历，或从较远的位置观察和理解事件 |

第一个方面使用以下概念：

- Valence（效价）：情绪偏向愉悦、正向，还是不愉悦、负向。
- Arousal（唤醒度）：情绪的激活程度。平静、松弛时较低；警觉、兴奋、激动时较高。
- Dominance（支配度／掌控感）：情绪中体现的力量和控制感，是能够掌控情境，还是感到无力、受外界支配。
- Dominant Emotion（主导情绪）：一个片段整体最突出的一类情绪。它与 Dominance 是不同概念。

第二个方面借鉴了两种关于心理距离的理论。

首先，Psychical Distance（心理距离）理论在讨论审美体验时指出，人可以受到作品内容的触动，同时暂时搁置自身现实中的利害关系和行动需要，留出观察、体会作品的空间。保持这种距离，也可以伴随情感投入。

为了进一步从文字中辨认距离，本研究还引入 Construal Level Theory（解释水平理论）。它关注对象在心理上与“此时此地的自己”有多接近：心理上较近的对象，往往以更具体、包含情境细节的方式被理解；较远的对象，往往以更抽象、概括的方式被理解。

借鉴这两种思路，本研究关注新闻通过怎样的写法，让读者贴近具体人物和经历，或保留观察、概括和分析事件的空间。我们据此设置了四个维度，用于判断新闻文字中的 Reader Emotional Distance（读者情绪距离）。具体含义以实验一的说明为准。

本次人工标注只要求你完成下列四类判断，不需要为所有概念逐项打分。

## 你将完成哪些任务

| 实验 | 阅读材料 | 需要回答的问题 |
| --- | --- | --- |
| 实验一：读者情绪距离 | 两篇全文 | 在四个维度上分别判断哪篇距离更远；再判断哪篇更像 AI 生成 |
| 实验二：读者情绪距离，第二组 | 两篇全文 | 在相同的四个维度上分别判断哪篇距离更远 |
| 实验三：唤醒度比较 | 同一篇文章的两组片段，每组两个 | 哪组整体唤醒度更高 |
| 实验四：主导情绪类别丰富度 | 两边各三个片段 | 哪边呈现的不同主导情绪类别更多；再判断哪边更像 AI 生成 |

每完成一个任务，提交一次对应实验的问卷。填写顺序为：

1. 填写或核对标注员编号、任务编号。

2. 回答本实验的阅读判断题。

3. 实验一、四另回答 AI 来源印象题。

4. 勾选“自主判断确认”，提交答卷。

你会收到一份带有本人编号的阅读材料。所有标注者使用相同的判断标准，但任务安排和材料中的 A/B 顺序可能不同，请始终使用自己的文件。

开始前，请注意：

1. 任务编号填写材料中的完整编号，例如 RDP007，不要自行改名或简写。

2. A/B 始终指你自己的材料中显示的两边。

3. 请读完本题要求的全部文字。各题都在 A、B 中选择一边；差别较小时，也请选择相对更符合标准的一边。

4. 可以分多次完成，请自行记录进度，避免漏题或重复提交。如发现编号、显示或提交问题，请联系研究者。

5. 请独立判断，不与其他标注者讨论答案。可以查词或使用翻译工具帮助理解个别词句，但不要让 AI 分析情绪类别、比较文章、选择答案或确认你的选择。请勿直接依据全文翻译稿选择答案，以免翻译改变英文原文的情绪表达。

6. 部分新闻材料可能涉及灾难、冲突、死亡等令人不适的内容。如你在阅读过程中感到不适，可以暂停或停止参与。

## 实验一：Reader Emotional Distance（读者情绪距离）

每个任务提供两篇全文，分别标为 Article A（文章 A）和 Article B（文章 B）。

这里的“距离”指文章通过写法，让读者更接近具体人物、现场和事件进展，还是更像从外部观察、概括和分析事件。它不取决于新闻发生地离你多远，也不取决于你是否喜欢或关心这个话题。

请在 D1–D4 四个维度上，分别选择距离更远的一篇。四个维度可以选择不同的文章。

每个维度有三条英文参考描述，下面附中文翻译。描述方向并不完全相同：有的描述较近的写法，有的描述较远的写法。请结合该维度的说明综合判断，不需要逐条打分。

### D1 — Social/Narrative Positioning（社会／叙事位置）：主要通过谁来呈现事件？

1. This article's events are mainly driven by the actions or statements of organizations and official roles rather than by named individual people.

这篇文章中的事件主要由组织及官方角色的行动或发言推动，而不是由有姓名的具体个人推动。

2. This article presents the events through the experiences, actions, or perspectives of identifiable individuals.

这篇文章通过可辨识的具体个人的经历、行动或视角呈现事件。

3. The human actors in this article are mostly referred to as groups, institutions, roles, or unnamed categories rather than named or individualized people.

这篇文章中的人物大多以群体、机构、角色或未具名的类别出现，而不是有姓名或具有个体特征的人。

综合看三个方面：文章是否主要围绕机构或官方角色的行动、发言展开；人物是否更多以群体、职务或笼统类别出现；是否较少展开具体个人的经历、行动和视角。越偏向这些写法，距离通常越远。

注意，不能只数人名。有姓名的官员，也可能主要作为官方角色出现。

### D2 — Concreteness–Abstraction（具体性／抽象性）：主要通过具体描述，还是抽象概括来呈现事件？

1. This article uses everyday, tangible language rather than formal, technical, or conceptual terminology.

这篇文章使用日常、具体的语言，而不是正式、技术性或概念性的术语。

2. The language in this article tends toward abstract, generalized expression rather than vivid, scene-level description of specific actions and events.

这篇文章的语言倾向于抽象、概括性的表达，而不是对具体行动和事件进行生动的场景描写。

3. This article explains events mainly through broader patterns, trends, or systemic analysis rather than through specific scenes or individual cases.

这篇文章主要通过更广泛的规律、趋势或系统性分析解释事件，而不是通过具体场景或个案展开。

综合看三个方面：正式、技术性或概念性用语是否更多，日常具体表达是否较少；是否偏重抽象概括，较少描写具体行动和场景；是否主要通过总体规律、趋势或系统性分析展开，而非具体场景和个案。越偏向这些写法，距离通常越远。

### D3 — Temporal Immediacy（时间即时性）：事件读起来像正在展开，还是已经结束、正在被回顾？

1. This article uses present-tense narration, direct quotes, or real-time descriptions that make the events feel as though they are happening now rather than being recounted after the fact.

这篇文章使用现在时叙述、直接引语或实时描述，让事件读起来仿佛正在发生，而不是在事后被讲述。

2. This article frames the events through broad temporal references or long-range time spans rather than through close, moment-by-moment temporal detail.

这篇文章通过宽泛的时间表述或较长的时间跨度呈现事件，而不是通过紧贴事件进程、逐时刻展开的时间细节呈现。

3. This article reads as a completed, after-the-fact account rather than a story still unfolding.

这篇文章读起来像一份完整的事后叙述，而不是一个仍在展开的故事。

综合看三个方面：是否较少营造“正在发生”的感觉；是否更多使用宽泛的时间表述或较长时间跨度，较少呈现紧密的过程细节；整体是否更像事后整理的完整经过。越偏向这些写法，距离通常越远。

这里判断的是叙述方式，不是事件实际发生的年代远近。

### D4 — Interpretive Framing（解释性框架）：作者在报道事实之外，加入了多少对事件意义的解释？

1. This article goes beyond reporting facts and actively interprets the meaning or significance of the events described.

这篇文章在报道事实之外，还主动解释所述事件的含义或重要性。

2. This article primarily reports what happened without interpreting why the events matter or what they mean.

这篇文章主要报道发生了什么，而不解释这些事件为什么重要或意味着什么。

3. This article contains the writer's own analytical commentary beyond simply reporting what happened and what sources said.

这篇文章在报道发生了什么以及消息来源说了什么之外，还包含作者自己的分析性评论。

综合看三个方面：文章是否主动解释事件的意义或重要性；是否较多讨论“这意味着什么、为什么值得关注”；是否在事实和消息来源的表述之外，加入作者自己的分析性评论。

在本维度中，作者越多站在解释、分析事件的位置，距离越远；越主要呈现发生了什么，距离越近。

完成四个距离判断后，还需回答：

哪篇文章更像由 AI（人工智能）生成？

请依据自己对 AI 生成文本的了解和阅读印象选择 A 或 B。这是相对印象判断，不意味着两篇文章一定分别来自人类和 AI。请先完成距离判断，再回答这一题。

## 实验二：Reader Emotional Distance（读者情绪距离，第二组）

本实验使用另一组文章，每个任务同样提供 Article A（文章 A）和 Article B（文章 B）两篇全文。

请沿用实验一的四个标准，分别判断：

- D1：哪篇更偏向通过机构、角色或群体呈现事件，距离更远？
- D2：哪篇更偏向抽象概括和系统性分析，距离更远？
- D3：哪篇更像事后回顾，较少呈现正在展开的感觉，距离更远？
- D4：哪篇加入了更多对事件意义的解释和作者分析，距离更远？

每个维度都需要综合对应的三条参考描述。四个维度可以选择不同文章。

## 实验三：比较 Arousal（唤醒度）

每个任务提供 Region A（区域 A）和 Region B（区域 B）。两组来自同一篇文章，每组包含两个片段。片段不一定相邻，组内按原文先后顺序展示。

Arousal（唤醒度）指文字表达的情绪处于多高的激活状态：

- 较低：平静、松弛、低激活。
- 较高：警觉、紧张、兴奋、激动。

正面和负面情绪都可能具有较高唤醒度。例如，兴奋的喜悦和惊恐都可能是高唤醒的。

问卷会问：

哪组整体更像文章中唤醒度较高的区域？

请综合每组的两个片段，选择 Region A 或 Region B。

## 实验四：比较 Dominant Emotion（主导情绪）的类别丰富度

每个任务仍标为 Article A（文章 A）和 Article B（文章 B），但每边只展示三个片段，不是全文。片段按原文先后顺序排列。

Dominant Emotion（主导情绪）是一个片段整体最突出、最主要表达的情绪类别。一个片段可能包含多种情绪，请判断其中最占主导的一类。

本实验采用以下七类。请按表中的归类判断；同一大类中的不同情绪，在本任务中算作同一种类别。

| 类别 | 本实验包含的情绪 |
| --- | --- |
| anger（愤怒） | 愤怒、恼怒或烦躁、不赞同 |
| disgust（厌恶） | 厌恶 |
| fear（恐惧） | 恐惧、紧张 |
| joy（喜悦） | 钦佩、觉得有趣或好笑、赞同、关心、渴望、兴奋、感激、喜悦、爱或喜爱、乐观、自豪、释然 |
| sadness（悲伤） | 失望、尴尬、悲痛、懊悔、悲伤 |
| surprise（惊讶） | 困惑、好奇、意识到或领悟、惊讶 |
| neutral（中性／无明显情绪） | 没有明显情绪表达 |

请按两步判断：

1. 分别判断每个片段最突出的主导类别。

2. 比较两边的三个片段，各呈现了多少种不同的主导情绪类别。同一类别重复出现只计一次，neutral 也计作一种。

例如：

- “片段一主导情绪：喜悦；片段二主导情绪：喜悦；片段三主导情绪：悲伤”是两种类别。
- “片段一主导情绪：喜悦；片段二主导情绪：悲伤；片段三主导情绪：惊讶”是三种类别。

问卷会先问：

哪边的三个片段呈现了更多不同的主导情绪类别？

你只需要选择 A 或 B，不需要在问卷中逐段填写类别。

随后会问：

哪组片段更像由 AI（人工智能）生成？

请依据自己对 AI 生成文本的了解和阅读印象选择 A 或 B。这是相对印象判断，不意味着两组片段一定分别来自人类和 AI。

## 提交前

请再次核对标注员编号、任务编号，并勾选“自主判断确认”后提交答卷。

勾选表示：本题答案由你本人阅读材料后独立判断，未让 AI 直接评估或代为作答。请勿直接依据全文翻译稿选择答案，以免翻译改变英文原文的情绪表达。
