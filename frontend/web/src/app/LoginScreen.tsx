// 为什么有这个文件：账号密码登录页。
// 它解决什么问题：只提供正式账号密码登录；不预填、不内置任何账号口令，不提供令牌直登入口。

import React, { useEffect, useState } from 'react';
import { Alert, Button, Card, Input } from 'antd';
import { LockOutlined, UserOutlined } from '@ant-design/icons';
import { BrandMark } from '../shared/BrandMark.tsx';
import { fetchBranding, validateLoginForm, formatLoginErrorMessage, type Branding } from './login-auth-core.ts';

export interface LoginScreenProps {
  onPasswordLogin: (username: string, password: string) => Promise<void> | void;
  busy?: boolean;
  errorMessage?: string | null;
}

export function LoginScreen({ onPasswordLogin, busy = false, errorMessage: externalError = null }: LoginScreenProps) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);
  const [branding, setBranding] = useState<Branding | null>(null);
  const displayError = localError || externalError;
  // 产品名与横版 Logo 取界面品牌设置（PRD §5.12.1 验收⑤），登录前即可读取；读不到时用平台默认。
  useEffect(() => { let live = true; void fetchBranding().then(value => { if (live) setBranding(value); }); return () => { live = false; }; }, []);
  const isLoading = busy || submitting;

  const handlePasswordSubmit = async () => {
    setLocalError(null);
    const validation = validateLoginForm({ username, password });
    if (!validation.valid) {
      setLocalError(validation.message || '请填写完整的登录信息');
      return;
    }
    setSubmitting(true);
    try {
      await onPasswordLogin(username.trim(), password);
    } catch (err: unknown) {
      setLocalError(formatLoginErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="login-screen">
      <section className="login-brand">
        {branding?.logo_horizontal_url
          ? <img className="brand-logo" src={branding.logo_horizontal_url} alt="" data-testid="login-brand-logo" />
          : <BrandMark />}
        <h1 data-testid="login-product-name">{branding?.product_name || '智能投标系统'}</h1>
        <p className="login-tagline">从招标文件解析、评分镜像编排到合规导出，一套工作台完成技术标编制。</p>
        <ul className="login-features" aria-label="平台能力">
          <li className="login-feature">
            <span className="login-feature-dot is-ai" aria-hidden="true" />
            AI 流式编制：结构化大纲、事实变量与跨章引用自动落位
          </li>
          <li className="login-feature">
            <span className="login-feature-dot is-pass" aria-hidden="true" />
            红线实时核查：废标条款、数值冲突与评分要素缺失即时提示
          </li>
          <li className="login-feature">
            <span className="login-feature-dot is-ref" aria-hidden="true" />
            资料复用与导出：知识库、模板与合规检查一并打通
          </li>
        </ul>
        <div className="login-foot">
          ICG · 生产级投标工作台
        </div>
      </section>
      <section className="login-main">
        <Card className="login-card">
          <div className="login-card-head">
            <span className="login-eyebrow">账号登录</span>
            <h2>欢迎登录工作台</h2>
            <p>使用公司分配的账号进入投标项目空间</p>
          </div>
          {displayError && (
            <Alert
              type="error"
              showIcon
              closable
              message={displayError}
              onClose={() => setLocalError(null)}
              style={{ marginBottom: 16 }}
              data-testid="login-error-alert"
            />
          )}

            <div className="login-form">
              <label className="login-field-label" htmlFor="login-username">用户名</label>
              <Input
                id="login-username"
                prefix={<UserOutlined style={{ color: '#8A8F99' }} />}
                placeholder="请输入用户名 / 账号"
                value={username}
                onChange={e => {
                  setUsername(e.target.value);
                  if (localError) setLocalError(null);
                }}
                onPressEnter={handlePasswordSubmit}
                size="large"
                disabled={isLoading}
                autoComplete="username"
                data-testid="login-username-input"
              />

              <label className="login-field-label" htmlFor="login-password">密码</label>
              <Input.Password
                id="login-password"
                prefix={<LockOutlined style={{ color: '#8A8F99' }} />}
                placeholder="请输入登录密码"
                value={password}
                onChange={e => {
                  setPassword(e.target.value);
                  if (localError) setLocalError(null);
                }}
                onPressEnter={handlePasswordSubmit}
                size="large"
                disabled={isLoading}
                autoComplete="current-password"
                data-testid="login-password-input"
              />

              <Button
                type="primary"
                block
                size="large"
                onClick={handlePasswordSubmit}
                loading={isLoading}
                className="login-submit"
                data-testid="login-submit-button"
              >
                登 录
              </Button>

            </div>
        </Card>
      </section>
    </div>
  );
}
