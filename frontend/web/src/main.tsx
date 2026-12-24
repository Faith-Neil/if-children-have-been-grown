// 为什么有这个文件：启动 ICG 正式页面并装配设计主题与 React-Router 现代化路由环境。
// 它解决什么问题：所有页面共享中文组件、React-Router 浏览器路由上下文和固定的风险、建议颜色。
import React from 'react';
import ReactDOM from 'react-dom/client';
import { ConfigProvider, App as AntApp } from 'antd';
import zhCN from 'antd/es/locale/zh_CN';
import { BrowserRouter } from 'react-router-dom';
import App from './app/App';
import './shared/styles.css';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ConfigProvider locale={zhCN} theme={{
      token: {
        colorPrimary: '#5B5BF5', colorPrimaryHover: '#4A4AE0', colorPrimaryActive: '#3F3FD0',
        colorInfo: '#5B5BF5', colorLink: '#5B5BF5', colorLinkHover: '#4A4AE0',
        colorSuccess: '#12B886', colorWarning: '#E5A032', colorError: '#E5645C',
        colorText: '#18181B', colorTextSecondary: '#52525B', colorTextTertiary: '#8A8F99',
        colorBgLayout: '#F4F5F8', colorBgContainer: '#FFFFFF', colorBgElevated: '#FFFFFF',
        colorBorder: '#E8EAEF', colorBorderSecondary: '#EFF1F5', colorSplit: '#EFF1F5',
        borderRadius: 10, borderRadiusLG: 16, borderRadiusSM: 8,
        boxShadow: '0 4px 16px rgba(24, 24, 27, 0.06)',
        boxShadowSecondary: '0 12px 40px rgba(24, 24, 27, 0.10)',
        boxShadowTertiary: '0 1px 2px rgba(24, 24, 27, 0.04), 0 4px 16px rgba(24, 24, 27, 0.05)',
        fontSize: 14,
        fontFamily: '"Microsoft YaHei", "PingFang SC", sans-serif',
        controlHeight: 34,
        motionDurationMid: '0.2s',
        motionEaseInOut: 'cubic-bezier(0.4, 0, 0.2, 1)',
      },
      components: {
        Layout: { headerBg: 'transparent', siderBg: '#FFFFFF', bodyBg: '#F4F5F8' },
        Menu: { itemBg: 'transparent', itemSelectedBg: '#EEEEFF', itemSelectedColor: '#4A4AE0', itemColor: '#52525B', itemHoverBg: '#EFF1F5', itemBorderRadius: 10, itemHeight: 40 },
        Card: { borderRadiusLG: 16, headerBg: 'transparent', paddingLG: 20 },
        Button: { borderRadius: 10, fontWeight: 500 },
        Input: { borderRadius: 10 },
        Select: { borderRadius: 10 },
        Table: { headerBg: '#FAFBFC', headerColor: '#52525B', cellPaddingBlockSM: 10, cellPaddingInlineSM: 12, borderColor: '#EFF1F5' },
        Tabs: { horizontalItemGutter: 26, itemSelectedColor: '#18181B', inkBarColor: '#5B5BF5' },
        Segmented: { trackBg: '#EFF1F5', trackPadding: 3, itemSelectedBg: '#FFFFFF', itemSelectedColor: '#18181B', itemColor: '#52525B' },
        Drawer: { borderRadiusLG: 20 },
        Modal: { borderRadiusLG: 20 },
        Tooltip: { borderRadius: 8 },
      },
    }}>
      <AntApp>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </AntApp>
    </ConfigProvider>
  </React.StrictMode>,
);
