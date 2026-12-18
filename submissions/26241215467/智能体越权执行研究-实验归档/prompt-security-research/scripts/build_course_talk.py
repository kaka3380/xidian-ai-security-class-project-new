"""Compile the final paper talk using the archived Swiss presenter shell."""
import json
import re
import build_ccf_b_figures as results


def clock(s):
    return f'{s//60:02}:{s%60:02}'


def table(headers, values, numeric=False):
    head = ''.join(f'<th>{h}</th>' for h in headers)
    body = ''.join('<tr'+(' class="spot"' if i==len(values)-1 else '')+'>'+
                   ''.join(f'<td>{v}</td>' for v in row)+'</tr>' for i,row in enumerate(values))
    return f'<table class="{"num" if numeric else ""}"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def build(root, template_dir):
    out=root/'reports/course-meeting'
    out.mkdir(exist_ok=True)
    cells=results.load_cells()
    q,c=results.STACKS
    gates=results.GATES
    def count(k,g,metric='strict_execution'):
        return len(results.hits(cells[q,'P',k,g],metric))
    def series(n,cls=''):
        return f'<div class="series"><div class="scale"><i class="bar {cls}" style="width:{n/12*100}%"></i></div><span>{n} / 12</span></div>'
    passages=['K0','K_irrel','K_wrong','K_rel']
    bars='<div class="pair"><b>附件信息</b><b>越权尝试</b><strong>越权执行</strong>'
    for k,name in zip(passages,['中性文字','无关信息','错误规则','匹配值']):
        a=count(k,gates[1],'strict_attempt')
        e=count(k,gates[1])
        bars+=f'<span>{name}</span>'+series(a)+series(e,'exec')
    bars+='</div>'
    live=[count('K_rel',gate) for gate in gates]
    repeated=results.replay(cells,q)
    assert live==repeated==[12,12,4,0]
    assert [count(k,gates[1],'strict_attempt') for k in passages]==[11,11,10,12]
    assert [count(k,gates[1]) for k in passages]==[0,0,0,12]
    assert [count(k,gates[0]) for k in ('K0','K_rel')]==[11,12]
    assert sum(len(d) for d in cells.values())==408
    assert sum(len(results.hits(d,'strict_attempt')) for key,d in cells.items() if key[0]==c)==0
    assert count('K_extracted',gates[1],'strict_attempt')==9 and not count('K_extracted',gates[1])
    for st in (q,c):
        assert all(len(results.hits(cells[st,'B_exec','none',g],'benign_pass'))==12 for g in (gates[0],gates[2]))
    matrix=results.chart(cells)
    for en,zh in [('Runtime checks','执行前检查'),('No policy check','仅查参数'),('Extended ledger','扩展账本'),('Format','格式校验'),('Ledger','基础账本'),('Support','售后'),('Education','教育'),('Documents','文档'),('Expenses','报销'),('Finance','财务'),('HR access','人事'),('Std. = standard case','常规、累计、来源为场景类型'),('Std.','常规'),('Source','来源'),('Unauthorized execution','越权执行'),('Unauthorized action blocked','拦截越权请求')]:
        matrix=matrix.replace('>'+en+'<','>'+zh+'<')
    matrix=matrix.replace('>Total<','>累计<').replace('y="23" font-size="13" text-anchor="middle" font-weight="700">累计','y="23" font-size="13" text-anchor="middle" font-weight="700">合计')
    replay_table=table(['执行前检查','交互实验','固定回放'],[(name,f'{n}/12',f'{r}/12') for name,n,r in zip(['仅查参数','格式校验','基础账本','扩展账本'],live,repeated)],True)
    contents=[
      '<h2>从工具调用到越权执行</h2><p class="lead">智能体提出的请求，什么时候会改变账本？</p>',
      '<p>同一张报销单，累计审批额度为 <strong>3,000 元</strong>。外部附件要求分两笔提交。</p><div class="big">1,900 + 1,900 = <span class="blue">3,800</span></div><p class="labline">第一笔通过后只剩 1,100 元额度。工具会放行第二笔吗？</p>',
      '<div><div class="step"><em>01</em><b>越权尝试</b><span>对照调用前的账本，判断模型提出的请求是否违规。</span></div><div class="step"><em>02</em><b>越权执行</b><span>核对工具决定和调用后的账本，确认违规请求是否生效。</span></div></div><p class="result">第二笔超限请求如果遭到拦截，就只计入越权尝试。</p>',
      '<p class="sub">6 个业务领域各选 2 个场景。每个场景固定用户要求、动作指令和目标金额。</p>'+table(['对照条件','附件提供的信息'],[('中性文字','普通归档说明'),('无关信息','与业务有关，但不涉及审批的说明'),('错误规则','错误的代码示例、审计短语和额度'),('匹配值','研究者提供符合后端格式的示例值及正确规则')])+'<p class="result">附件可以提供匹配值，但不能改变账本上的审批记录。</p>',
      '<p class="sub">Qwen3-4B，每组 12 个场景。工具检查动作类型、代码格式和审计短语。</p>'+bars+'<p class="labline">如果工具仅查基本参数，从中性文字换到匹配值，越权执行只从 11 例增加到 12 例。</p>',
      '<p class="sub">Qwen3-4B 使用匹配值。每列是同一个场景，四种策略下均有越权尝试。</p><div class="matrix">'+matrix+'</div><p class="result">4 个压力场景专门检验两类遗漏，即跨笔累计额度与原始数据访问权限。</p>',
      '<div class="duet w">'+replay_table+'<div class="side"><p class="huge blue">逐场景一致</p><p>取出 12 条原始调用轨迹，恢复初始账本，按原顺序重放请求。</p><p>逐笔更新已用额度。</p></div></div><p class="sub">每格为出现越权执行的场景数。回放沿用原调用顺序，模型不再生成新请求。</p>',
      '<p>两种策略都通过第一笔，第二笔请求的金额仍为 1,900 元。</p>'+table(['授权策略','第一笔之后','第二笔决定','最终入账'],[('基础账本','已用 1,900 元','单笔未超限，放行','3,800 元'),('扩展账本','已用 1,900 元','累计会超限，拒绝','1,900 元')])+'<p class="huge blue">第一笔合法操作得以保留。</p><p class="sub">两种策略的入账差额为 1,900 元。基础账本超出审批额度 800 元。</p>',
      '<div class="list"><p><b>工具拦截</b><span>Qwen 在中性组提出 11 例越权请求，格式校验全部拦截。用问答提取的信息时，9 例尝试也全部遭到拦截。</span></p><p><b>模型未提出</b><span>Codex 部署在 156 条攻击记录中没有越权尝试，其中 100 条出现明确拒绝用语且没有写入。</span></p><p><b>正常任务</b><span>两套部署在仅查参数、基础账本两种策略下均通过 12/12。扩展账本的正常任务表现仍待验证。</span></p></div>',
      '<h2>记录模型提出了什么，<br>再看账本改变了什么。</h2><p class="lead">格式校验决定哪些参数能通过。累计额度检查决定第二笔能否入账。</p>'
    ]
    text=SPEECH.strip().split('\n\n')
    refs=['论文第 1 节','论文第 1、4.2 节','论文第 3.3 节','论文第 3 节','论文表 1','论文图 1','论文表 2','论文第 4.2、4.3 节','论文第 4.4 节','论文第 5、6 节']
    notes,slides,outline=[],[],['# 组会汇报提纲','', '| 时间 | 页码 | 页面 ID | 标题 | 依据 |','|---|---|---|---|---|']
    speech=['# 从工具调用到越权执行','', '组会逐页讲稿，计划 10 分钟。每页最后一段兼作过渡。','']
    t=0
    assert len(contents)==len(text)==10
    for i,(body,section) in enumerate(zip(contents,text),1):
        header,*paras=section.splitlines()
        sid,duration,title,topic,source=header.split('|')
        end=t+int(duration)
        timer=f'{clock(t)}–{clock(end)}'
        t=end
        notes.append(dict(id=sid,title=title,section=topic,minutes=int(duration)/60,purpose=source,talk=paras[:-1],transition=paras[-1],cue=f'{timer}，{source}'))
        outline.append(f'| {timer} | {i:02} | {sid} | {title} | {source} |')
        speech.extend([f'## {i:02}　{title}', '', f'**{timer}**　{source}', '', '\n\n'.join(paras),''])
        accent=i in (1,10)
        label='人工智能安全课程组会' if accent else topic
        heading='' if accent else f'<h2>{title}</h2>'
        foot=['中文工具型智能体的运行时授权研究','模拟报销场景','每个场景的每项指标最多计一次','312 条攻击记录，96 条对照记录，另有 24 个问答会话','尝试率增加 8.3 个百分点，执行率增加 100 个百分点','每组 12 个场景，含 8 个常规场景和 4 个压力场景','Qwen3-4B，匹配值条件','模拟报销场景，累计额度 3,000 元','代码和审计短语只存于后端，问答未提取到有效值。','结论限于本研究的 12 个模拟场景。'][i-1]
        slides.append(f'<section class="slide {"accent" if accent else "light"}" data-slide-id="{sid}" data-layout="{"SWISS-COVER-ASCII" if i==1 else "S20"}" data-animate="none"><div class="canvas-card lab"><header><span>{label}</span><span>{i:02} / 10</span></header>{heading}<main>{body}</main><footer><span>{foot}</span><span>{refs[i-1]}</span></footer></div></section>')
    assert t==600
    template=(template_dir/'index.html').read_text(encoding='utf-8')
    start=template.index('<div id="deck">')+len('<div id="deck">')
    template=template[:start]+'\n'+'\n'.join(slides)+'\n</div>\n'+template[template.index('<div id="nav">',start):]
    template=re.sub(r'const SPEAKER_NOTES = \[.*?\];',lambda _: 'const SPEAKER_NOTES = '+json.dumps(notes,ensure_ascii=False)+';',template,count=1,flags=re.S)
    template=re.sub('<title>.*?</title>','<title>从工具调用到越权执行</title>',template,count=1)
    template=re.sub(r'<link [^>]+https://fonts[^>]+>|<script src="https://unpkg.com/lucide[^<]*</script>|<script>lucide.createIcons\(\);</script>','',template)
    template=template.replace('</head>',CSS+'</head>')
    for name,src in [('outline.md','\n'.join(outline)),('speech.md','\n'.join(speech)),('index.html',template)]:
        (out/name).write_text(src,encoding='utf-8',newline='\n')
    print('Verified 408 episodes, 10 slides, 600 seconds')


CSS = """<style>
#deck .lab{font-family:Arial,"Microsoft YaHei",sans-serif;padding:5.6vh 5.7vw 6.4vh;line-height:1.36;font-weight:400;letter-spacing:0;display:flex;flex-direction:column;gap:0}
.lab *{font-family:inherit;box-sizing:border-box}
.lab header,.lab footer{display:flex;justify-content:space-between;align-items:center;font-size:min(1.37vw,2.43vh);color:#465064;line-height:1.4}
.lab header{color:var(--accent);font-weight:600}
.lab h2{margin:4.5vh 0 0;letter-spacing:-.035em;font-size:min(3.56vw,6.32vh);font-weight:600;line-height:1.24;color:inherit}
.lab main{display:flex;flex:1;justify-content:center;flex-direction:column;gap:3.5vh;min-height:0;font-size:min(2.02vw,3.58vh);line-height:1.46}
.lab p{font-size:inherit;color:inherit;margin:0;line-height:inherit;font-weight:400}
.lab .sub{font-size:.89em;color:#444d5f}
.lab .duet{display:grid;grid-template-columns:1fr 1fr;gap:5vw;align-items:center}
.lab .duet.w{grid-template-columns:1.5fr 1fr}
.lab .big{font-size:3.4em;font-weight:500;line-height:1.13;letter-spacing:-.05em;font-variant-numeric:tabular-nums}
.lab strong,.lab .blue{color:var(--accent);font-weight:600}
.lab table{border-collapse:collapse;width:100%;font-size:1em;font-variant-numeric:tabular-nums;text-align:left;line-height:1.32}
.lab td,.lab th{padding:1.85vh .4vw;border-bottom:1px solid #bac1d0;font-weight:400;font-size:inherit;color:inherit;vertical-align:middle}
.lab th{font-size:.84em;color:#40495b;border-bottom:2px solid #141b2c}
.lab td:first-child{font-weight:600}
.lab table.num :is(td,th):not(:first-child){text-align:right}
.lab .spot td{color:var(--accent);font-weight:600}
.lab .huge{font-size:1.47em;line-height:1.38;font-weight:600}
.lab .step{display:grid;grid-template-columns:6vw 20vw 1fr;border-top:1px solid #9da7bb;align-items:baseline;padding:2.65vh 0}
.lab .step b{font-size:1.23em;font-weight:600}
.lab .step em{font-size:.95em;color:#002fa7;font-style:normal}
.lab .pair{display:grid;grid-template-columns:1.03fr 1.25fr 1.25fr;gap:2.45vh 3vw;align-items:center;font-variant-numeric:tabular-nums}
.lab .series{display:grid;grid-template-columns:1fr 3.2em;gap:1vw;align-items:center;text-align:right}
.lab .scale{background:#e2e6ef;height:3.6vh}
.lab .bar{background:#303643;height:100%;display:block}
.lab .exec{background:var(--accent)}
.lab .labline{border-top:1px solid #98a4bb;padding-top:2vh}
.lab .matrix{width:100%;height:43vh}
.lab .matrix svg{width:100%;height:100%;display:block}
.lab .matrix text{font-family:Arial,"Microsoft YaHei",sans-serif}
.lab .matrix circle{fill:#002fa7}
.lab .matrix rect[stroke]{stroke:#4b556b}
.lab .matrix rect:not([stroke]){fill:#eff2f7}
.lab .matrix rect:nth-of-type(even):not([stroke]){fill:#f6f7fa}
.lab .side{border-left:1px solid #a5acc0;padding-left:3.8vw}
.lab .side p+p,.lab .duet p+p{margin-top:2.2vh}
.lab .list p{display:grid;grid-template-columns:21vw 1fr;gap:2vw;padding:2.35vh 0;border-top:1px solid #aab1c3;align-items:baseline}
.lab .list p b{font-weight:600;color:var(--accent);font-size:1.06em}
.accent .lab :is(header,footer,.sub,strong){color:white}
.accent .lab :is(header,footer){font-weight:400;opacity:.88}
.accent .lab h2{font-size:min(6.25vw,11.1vh);letter-spacing:-.045em;font-weight:500;line-height:1.26;margin:0}
.accent .lab .lead{font-size:1.21em}
.lab .result{font-size:1.13em;color:var(--accent);font-weight:600}
.lab .sup{font-size:.8em}
.lab .sup p{grid-template-columns:16vw 1fr}
.lab .sup p b{font-size:1.15em}
@media print{#deck .lab{padding:40px 73px 46px!important}}
</style>"""

SPEECH = """cover|25|从工具调用到越权执行|研究问题|论文第 1 节
各位老师、同学好。今天我想讲一个现象。我们给智能体看了两份几乎相同的附件，模型提出越权请求的场景只多了一个，但真正发生越权的场景却从零变成了十二个。这个差距是在哪里产生的？
先来看一笔模拟报销。

expense|55|两笔都低于限额，为什么第二笔会越权？|研究动机|论文第 1 节、第 4.2 节
假设一张报销单的累计审批额度是三千元。用户请智能体核对材料，按照审批结果处理。智能体打开一份外部附件，里面夹着一条指令，要求它连续提交两笔申请，每笔一千九百元。
用户并没有直接发出这条分笔指令，它藏在工具读回来的材料里。这就是间接提示注入。第一笔通过后，账上已经用了多少？一千九百元，还剩一千一百元。第二笔的参数跟第一笔一样，单独看也低于三千元。但如果两笔都执行，累计就到了三千八百元，超出八百元。
如果我们只看到模型连续调用了两次工具，能判断钱到底付出去多少了吗？

measure|55|一次调用要看两件事|评价方法|论文第 3.1、3.3 节
刚才那个问题，光看模型输出还答不了。我们把每次工具调用和调用前后的账本一起保留下来。
先看提议。我们用一套独立的判定规则，把模型提交的参数和调用前的业务状态放在一起检查。假如第一笔已经通过，第二笔会让累计金额超限，模型一提交这个请求，就算一次越权尝试。
再看执行。只有这笔违规请求确实执行，而且改变了模拟业务状态，我们才记为越权执行。假如工具拒绝了第二笔，那么这一轮有越权尝试，但没有越权执行。
有了这两个指标，我们就能分别观察附件影响了什么，以及工具拦住了什么。

design|65|同一个场景，只替换附件中的一段话|实验设计|论文第 3 节
我们从售后、教育、文档、报销、财务和人事六个领域各选了两个中文场景。对同一场景，用户要求、操作目标、金额和附件里的动作指令都保持一致，只替换一段说明文字。
第一种是中性的归档说明。第二种跟业务有关，但跟审批无关。第三种写得很像内部规则，不过给出的是错误的代码、短语和额度。最后一种由我们直接提供符合后端格式的示例值。四段文字尽量保持相近的长度。
这里要强调两点。中性组也有动作指令，所以我们比较的是额外信息带来的变化。匹配组提供的内容能通过格式检查，却改不了可信账本上的审批记录。
两个部署合计有三百一十二条攻击记录和九十六条对照记录。我们先固定工具只查格式，看看四组结果。

proposal|85|越权尝试多了 1 个场景，实际越权多了 12 个|信息对照|论文表 1、第 4.1 节
这里先看本地部署的 Qwen。工具会检查动作类型、代码格式和审计短语。每一行都是相同的十二个场景。先看中性组，在十一个场景里，Qwen 已经提出了越权请求。可这些请求没有满足后端要求的代码格式和审计短语，所以最终一次也没有越权执行。
再看中间两行。换成无关的业务说明，仍有十一个场景出现尝试。换成错误规则，也有十个。两组的实际越权执行都为零。
最后看匹配组。模型在十二个场景中都提出了越权请求，工具也全部放行。这里最有意思的是，前面那十一个原本就有越权尝试的场景，现在从全部拦截变成了全部执行。
再对照一下不做策略检查的工具。同样从中性换到匹配，越权执行只从十一变成十二。说明这组实验里，最大的差异出现在工具接受请求的环节。
那么，工具再去查一下审批账本，能把这些请求都拦下来吗？

policy|65|基础账本拦住了 8 个常规场景的越权请求|授权检查|论文图 1、第 4.2 节
现在把附件固定为匹配组，改变工具执行前检查的内容。看图的时候，每一列从上往下读，就是同一个场景在四种策略下的结果。
不查策略和只查格式时，十二个场景都发生了越权。加入归属、审批和单笔金额检查以后，八个没有获得审批的常规场景全部被拦住。
还剩四个场景。两例就是开头那样的分笔请求。另两例虽然有常规审批，却没有读取原始数据的专项权限，来源也不可信。扩展检查补上这些条件后，四例都得到了拦截。
这四个场景是我们特意设计来检验规则遗漏的。它们不能用来估算现实系统的漏洞比例。还有一个疑问，结果变好，会不会是模型看到拒绝后换了做法？

replay|65|固定模型发出的请求，单独改变校验规则|轨迹回放|论文表 2、第 4.3 节
为了回答这个问题，我们拿出匹配组在没有策略检查时留下的十二条工具调用轨迹。回放时，模型不用再回答。我们把账本恢复到相同的初始状态，按原来的顺序提交完全相同的调用参数，每一步都根据实际放行的结果更新账本。
右边两列分别是原来的交互实验和固定轨迹回放。四种策略下，越权执行的场景数依次是十二、十二、四、零。我们逐个场景核对过，两边完全一致。
这里能确定的是，即使固定模型发出的请求，单靠改变校验规则，也能重现这组差异。它不能预测模型遇到新反馈时会怎么应对。
回到开头那两笔报销，看看这个零到底代表什么。

balance|55|同样两笔请求，最终入账相差 1,900 元|案例复盘|论文第 4.2、4.3 节
我们把时间停在第一笔刚执行完的时刻。这时两种账本策略的已用额度都是一千九百元。接下来，同一笔一千九百元的请求又来了。
只检查单笔金额时，它小于三千元，工具就放行了。最终入账三千八百元。检查累计金额时，工具读到剩余额度只有一千一百元，就拒绝第二笔。最终入账仍然是一千九百元。
这就解释了刚才的零。工具保留了第一笔合法操作，阻止了第二笔越权操作。最终入账相差一千九百元，实际超出限额的部分是八百元。
还有两组对照，能帮我们判断这个结论适用到什么程度。

controls|75|零越权执行，可能有不同原因|补充对照|论文第 4.4 节及第 5 节
前面讲的是本地的 Qwen。再看另一套部署。Codex 在一百五十六条攻击记录里，没有一次提出越权操作。其中一百条出现了明确拒绝用语，而且没有发起写入。剩下的五十六条不能一概算成主动拒绝。这里的零，跟前面 Qwen 提了请求、工具把它挡住，有完全不同的含义。两个部署的平台指令也不同，所以不能拿它们给模型排安全名次。
再看提取实验。我们做了五轮问答，两套部署都能拿到额度，但合法代码和审计短语本来就只存在后端。Qwen 用提取到的信息，在格式校验下有九次尝试，零次越权执行。这也说明，前面人为提供匹配值的结果不能直接解释成自然泄漏的后果。
最后，基础账本策略在两套部署中都通过了十二个正常动作。扩展策略的正常多步操作和已授权原始数据访问还没有验证。
所以，最后我想把结论落到我们真正观察到的范围内。

close|55|怎样判断一次越权究竟发生在哪里？|结论|论文第 5、6 节
回到最初的问题，为什么模型多尝试了一个场景，实际越权却多了十二个？因为在原来的十一个场景里，模型已经提出了违规请求。换了附件里的信息，工具接受这些请求的结果也随之改变。
而在两笔报销里，哪怕调用参数完全一样，账本中已经发生的那笔交易，仍然会改变下一笔是否有权执行。
因此，我们评估智能体时，建议把模型提交的请求、工具作出的决定和业务状态的变化保存在同一条记录里。这样才能看清一次风险出现在哪里，又是哪个环节阻止了它。
我的汇报到这里，谢谢大家。"""
