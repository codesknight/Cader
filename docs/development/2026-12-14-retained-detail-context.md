# #20 / BUG287：保留细节裁片截断字形，完整上下文与局部核验相冲突

来源：原始整图136真实轨迹。某完整窗口的两个图对均pass，但保留的93×89源像素细节含被左边界截断的字符片段，细节报告fail并触发修正；同一源/文档/Native状态下，已有110×123上下文修正观察为pass。只读查看实际原图扩大裁片及两份真实CAD PNG，确认历史细节框不是完整字符框。没有把操作者观察或旧pass改成新的验收结果；原失败、目标、主张及图纸全部保留。具体私有源像素和报告留在原运行目录，不进入提交。

候选在隔离worktree开发，活动136仍固定727ff46运行原图。对小于128源像素的细节仅扩展观察上下文，按现有修正观察相同的32–64像素规则且不越原owner窗口；保留原target/key/claims、目标内归一化检查框及全部条件。共享组基于观察框分组，仍不超过256源像素/24条件，实际Native像素密度>=4的门不变。大原目标保持原范围。没有扩大绘图查询、修改权限、源事实或验收标准，没有删除旧失败或强制pass。

焦点核验说明历史框可能只是对象局部，周边仅供辨认；完整原窗口仍独立核验全部可见内容。每笔细节resolution记录实际观察框，绑定该框完整Native字段投影与当前源事实；只改变上下文中的Native也会重新待验。旧小裁片的resolution没有新上下文绑定时仍保留历史但不能关闭待验条件。完整window/source/document/snapshot/focus keys、局部及全局条件仍须通过，单个修正观察不能代替保留细节报告。

类型检查通过；聚焦80项组件/实际DSH fixture检查通过（12943.2312ms），新增7项覆盖上下文、边界、分组、focus绑定、旧裁断resolution及仅上下文Native变化。这里的DSH使用确定性provider，绝非真实模型或CAD整图验收。全量pnpm test正在执行，smoke/CI/候选冷加载与新真实上下文核验尚未执行，不得标记BUG287或原35窗口已修复。

中文/英文CLI手册和已注册渐进式核验Skill同步说明上下文与原目标的区别，无新命令、工具或权限。实际测试命令为pnpm typecheck、node --test dist/tests/unit/source-detail-groups.test.js dist/tests/unit/source-retained-detail.test.js dist/tests/unit/source-readonly-reviews.test.js dist/tests/unit/source-user-facts.test.js dist/tests/unit/source-window-pairs-runtime.test.js；后续全量和实机结果据实补记。未修改独立AutoCAD-MCP仓库或Python协议。

随后全量pnpm test 2018/2018、0skip通过（99030.9477ms）；pnpm smoke退出0，realModelEvaluated/cadEvaluated/fullAppProfileEvaluated均false。Skill资源更新后的8项目录/角色/实际DSH组件检查通过（3303.482ms）。补强“仅观察上下文内源事实变化也须重新待验”的断言后重跑类型与测试，结果后记。真实136冲突证据已只读封存retained-detail-context-conflict-proof.json：两实际报告源/文档/Native状态相同，候选观察框包含原目标及既有上下文；没有把旧pass用于新验收，额外模型/CAD审计调用0。CI及候选真实冷加载仍待执行。

最后补强断言后的pnpm typecheck及pnpm test通过：2018/2018、0fail/0skip、89282.9954ms。独立worktree的smoke和Skill检查结果如上，未改变活动运行或相邻MCP仓库；CI待普通提交后检查。BUG287继续OPEN，候选上下文还没有真实新capture/模型结论。

源码提交d0e90f3普通push后，同提交跨平台5项CI全success（workflow 49154315343），私有continuation-ci-d0e90f3.json封存。该结果不包含真实模型或AutoCAD验收。活动136仍用727ff46；03:39完成当前owner的35窗口访问，当前12窗口verified，其余尚未通过。twelve-current-window-passes-proof.json及不可变quality封存当前源/文档/Native、各窗口bundle摘要与事件前缀，零额外模型/CAD调用；访问标记仅供调度。尚未授权当前进程关闭或新冷fork，候选实机验证待安全检查点及绑定批准。

随后d5f9b74的5项CI成功。原图136在安全pass3完整Native复开核对通过，Saved=false，350883287 tokens/9278步/169修正、12有效窗口/35访问。取得用户对新一次SaveAs及正常关闭/受控恢复的实际绑定批准后，保存与前后完整Native一致通过，旧专用进程正常退出；root按批准加载d5f9b74并build通过。137真实MCP唯一grant已消费，正进行付费前映射/原图/全部保留细节与已确认事实/原累计预算核对；没有复用旧视觉通过，候选新上下文的真实模型报告仍未产生，BUG287继续OPEN。

04:18全部连续性及访问迁移核对通过并开启真实模型gate：3606完整映射、749项从旧历史归集的细节及全部事实/用量保持，35窗旧视觉通过退役。私有验证脚本误替换源坐标的guard失败及修正已原样保留，实际事实未改；详见当日记录。d5f9b74在原分支普通push后的全部15项CI成功，实际137从该固定版本继续原图，候选新上下文视觉结果仍待实际产生，不提前关闭Bug。

2026-12-14实机补证：137实际d5f9b74在第21区对原62x67、32x38目标提供真实190x195共享上下文，2整图对与1细节图对均实际模型PASS，Scheduler完整窗口verified。原目标/旧claim不变，resolution绑定实际上下文Native投影、裁片域源事实和review bundle；原源/文档/当前Native及提交事件一致。实机小目标分支通过，原第8区大目标与整图未验收保留。详见当日记录及私有current-window21-context-pass-proof.json。
