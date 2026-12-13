# #20 / BUG286：同一视觉证据跨修正窗口重复复验

来源：新版135真实原图运行在CAD_REVIEW_REUSE_DENIED安全停止并正常保存。实际manifest/事件核对：第8区已完成的复验与随后第9区失败复验具有完全相同的image_ref、证据epoch、图像SHA256、Native快照及scope ID；原生变更仅fork/save，未知0。底层同一capture仅允许一次复验的守卫正确拒绝了第二次请求。

根因：reassessSourceRepair仅在各窗口自己的history查找既有登记，同一运行共享的capture可能用于重叠修正框，跨窗口查找不到已经完成的同epoch登记。隔离候选增加按runtime对象隔离的WeakMap登记，保留原窗口持久化记录，在请求前同步登记；已有本地失败仍保留优先约束，跨窗口失败也不能重新投票。只返回已完成、usable且仍由isCadReviewCurrent确认的报告。不复制一笔新模型回执、不更改原报告/源事实/通过条件，不改live.ts的CAD_REVIEW_REUSE_DENIED守卫，不跨runtime或受控新连接借用凭证。预算拒绝沿用原deferred_budget正常续轮规则。

新增5项回归：跨独立history复用pass/fail/uncertain且第二次真实入口守卫不会被调用；失败不能通过换history重试；不同runtime彼此隔离。现有Native/像素/无效报告/源事实变化等测试继续覆盖。组件fixture清楚标注，不是模型或CAD整图验收。

实际本地检查：Node24.9.0/pnpm11.28.5，pnpm typecheck通过；node --test dist/tests/unit/source-repair-reassessment.test.js 19/19；pnpm test 2011/2011、0skip（163235.3059ms）。Harness smoke、CI和新版本真实冷加载仍待核对。当前135原窗口及失败、保存稿、执行账本保留，不重放Native写入，BUG286保持OPEN。
