// 为什么有这个文件：刷新页面后恢复会话需要几百毫秒到几秒，这段时间要有稳定的品牌化等待界面。
// 它解决什么问题：旧版只有一行纯文字，既不好看、也容易被误认为“掉回了登录页”；
// 这里给出明确的进度反馈，网络异常时还能原地重试，不会清掉登录状态。

import { Button } from 'antd';
import { BrandMark } from '../shared/BrandMark.tsx';

export interface BootScreenProps {
  error?: string | null;
  onRetry?: () => void;
  title?: string;
  note?: string;
}

export function BootScreen({ error = null, onRetry, title = '正在恢复上次的工作现场', note = '校验登录状态，同步项目数据…' }: BootScreenProps) {
  return (
    <div className="app-boot" role="status" aria-live="polite" data-testid="app-boot">
      <div className="app-boot-card">
        <BrandMark />
        {error ? (
          <>
            <p className="app-boot-title">暂时无法进入工作台</p>
            <p className="app-boot-note">{error}</p>
            {onRetry && (
              <Button type="primary" onClick={onRetry} data-testid="app-boot-retry">
                重新连接
              </Button>
            )}
          </>
        ) : (
          <>
            <p className="app-boot-title">{title}</p>
            <div className="app-boot-track" aria-hidden="true">
              <span />
            </div>
            <p className="app-boot-note">{note}</p>
          </>
        )}
      </div>
    </div>
  );
}
