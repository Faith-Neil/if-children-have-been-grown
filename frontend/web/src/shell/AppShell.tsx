// 为什么有这个文件：用已批准的 ProLayout 放侧栏、顶栏和内容区。
// 它解决什么问题：保留原 ICG 深色侧栏、白顶栏和菜单，而不是再手写一套外壳。
import { Children, type ReactNode } from 'react';
import { Button } from 'antd';
import { MenuFoldOutlined, MenuUnfoldOutlined } from '@ant-design/icons';
import { ProLayout } from '@ant-design/pro-layout';
import { BrandMark } from '../shared/BrandMark.tsx';
import { useBreakpoint, type BreadcrumbItemData } from './responsive.ts';
import { BreadcrumbNav } from './BreadcrumbNav.tsx';

const proLayoutToken = {
  bgLayout: '#F4F5F8',
  colorPrimary: '#5B5BF5',
  header: {
    colorBgHeader: 'rgba(255,255,255,0.72)',
    colorHeaderTitle: '#18181B',
    heightLayoutHeader: 56,
    colorTextRightActionsItem: '#52525B',
    colorBgRightActionsItemHover: '#EFF1F5',
    colorTextMenu: '#52525B',
    colorTextMenuSelected: '#4A4AE0',
    colorBgMenuItemSelected: '#EEEEFF',
  },
  sider: {
    colorMenuBackground: '#FFFFFF',
    colorMenuItemDivider: '#E8EAEF',
    colorTextMenu: '#52525B',
    colorTextMenuSecondary: '#8A8F99',
    colorTextMenuSelected: '#4A4AE0',
    colorTextMenuActive: '#4A4AE0',
    colorTextMenuItemHover: '#18181B',
    colorBgMenuItemSelected: '#EEEEFF',
    colorBgMenuItemHover: '#EFF1F5',
    colorBgMenuItemActive: '#E6E6FF',
    colorTextMenuTitle: '#18181B',
    colorTextSubMenuSelected: '#4A4AE0',
    colorBgCollapsedButton: '#FFFFFF',
    colorTextCollapsedButton: '#52525B',
    colorTextCollapsedButtonHover: '#5B5BF5',
    paddingInlineLayoutMenu: 8,
    paddingBlockLayoutMenu: 8,
  },
  pageContainer: {
    colorBgPageContainer: '#F4F5F8',
    paddingInlinePageContainerContent: 0,
    paddingBlockPageContainerContent: 0,
    colorBgPageContainerFixed: '#FFFFFF',
  },
};

export function AppShell({ collapsed, onCollapsed, menuPath, menu, onNavigate, breadcrumb, breadcrumbs, actions, children }: {
  collapsed: boolean;
  onCollapsed: (collapsed: boolean) => void;
  menuPath: string;
  menu: { path: string; name: string; icon: ReactNode }[];
  onNavigate: (path: string) => void;
  breadcrumb?: ReactNode;
  breadcrumbs?: BreadcrumbItemData[];
  actions: ReactNode;
  children: ReactNode;
}) {
  const breakpoint = useBreakpoint();
  const shellClassName = [
    'icg-shell',
    collapsed ? 'icg-shell-collapsed' : '',
    `breakpoint-${breakpoint.tier}`,
  ].filter(Boolean).join(' ');

  const breadcrumbContent = breadcrumbs ? (
    <BreadcrumbNav items={breadcrumbs} onNavigate={onNavigate} />
  ) : (
    breadcrumb
  );

  return <ProLayout className={shellClassName} data-breakpoint={breakpoint.tier} title="智能投标系统" logo={<BrandMark />} layout="mix" navTheme="light" locale="zh-CN" fixSiderbar fixedHeader siderWidth={216} breakpoint={false} disableMobile collapsed={collapsed} onCollapse={onCollapsed} contentStyle={{ padding: 0 }} token={proLayoutToken} location={{ pathname: menuPath }} route={{ path: '/', routes: menu }} menu={{ locale: false }} headerTitleRender={false} menuHeaderRender={(logo, title) => <a>{logo}{title}</a>} menuItemRender={(item, dom) => {
    const path = item.path || '/workbench';
    return <a href={path} onClick={event => { if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return; event.preventDefault(); onNavigate(path); }}>{dom}</a>;
    }} collapsedButtonRender={collapsed => <Button className="sider-collapse-btn" type="text" size="small" aria-label="收起或展开导航" title={collapsed ? '展开导航' : '收起导航'} icon={collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />} onClick={() => onCollapsed(!collapsed)} />} headerContentRender={() => <div className="topbar-leading">{breadcrumbContent}</div>} actionsRender={() => Children.toArray(actions)} footerRender={false} pageTitleRender={() => 'ICG · 智能投标系统'} ErrorBoundary={false}>{children}</ProLayout>;
}
