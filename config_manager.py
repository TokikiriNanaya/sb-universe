"""
300英雄宅基地自动任务工具 - 配置模块
"""
import yaml
from typing import Dict, Any, List, Optional


class AccountConfig:
    """单个账号配置"""
    
    def __init__(self, name: str, token: str):
        self.name = name
        self.token = token
    
    def __repr__(self):
        return f"AccountConfig(name='{self.name}', token='{self.token[:8]}...')"


class Config:
    """配置管理类"""
    
    def __init__(self, config_path: str = 'config.yaml'):
        self.config_path = config_path
        self._config = self._load_config()
        self._accounts = self._parse_accounts()
    
    def _load_config(self) -> Dict[str, Any]:
        """加载YAML配置文件"""
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            raise FileNotFoundError(f"配置文件不存在: {self.config_path}")
        except yaml.YAMLError as e:
            raise ValueError(f"配置文件格式错误: {e}")
    
    def _parse_accounts(self) -> List[AccountConfig]:
        """解析账号配置"""
        accounts = []
        
        # 从accounts列表中解析
        if 'accounts' in self._config and self._config['accounts']:
            for acc in self._config['accounts']:
                name = acc.get('name', f'账号{len(accounts)+1}')
                token = acc.get('token')
                if token:
                    accounts.append(AccountConfig(name=name, token=token))
        
        if not accounts:
            raise ValueError("未配置任何账号，请在config.yaml的accounts中添加账号")
        
        return accounts
    
    @property
    def accounts(self) -> List[AccountConfig]:
        """获取所有账号配置"""
        return self._accounts
    
    @property
    def account_count(self) -> int:
        """获取账号数量"""
        return len(self._accounts)
    
    @property
    def api_base_url(self) -> str:
        """获取API基础URL"""
        return self._config.get('api_base_url', 'https://300zjd.tygms.cn/')
    
    @property
    def monthly_signin_task_ids(self) -> list:
        """获取月度累计签到奖励ID列表 (3天/7天/15天/28天)"""
        return self._config.get('monthly_signin_task_ids', [2001, 2002, 2003, 2004])
    
    @property
    def request_delay(self) -> float:
        """获取请求延迟时间(秒)"""
        return self._config.get('request_delay', 1.0)
    
    @property
    def account_delay(self) -> float:
        """获取账号间延迟时间(秒)"""
        return self._config.get('account_delay', 5.0)
    
    @property
    def max_retries(self) -> int:
        """获取最大重试次数"""
        return self._config.get('max_retries', 3)
    
    @property
    def retry_delay(self) -> float:
        """获取重试间隔时间(秒)"""
        return self._config.get('retry_delay', 5.0)
    
    @property
    def timeout(self) -> int:
        """获取请求超时时间(秒)"""
        return self._config.get('timeout', 30)
    
    @property
    def notify_url(self) -> str:
        """获取掉线通知推送URL（OneBot v11 HTTP API 完整URL，留空则关闭推送）
        
        示例: http://127.0.0.1:3000/send_private_msg?user_id=1406497296&access_token=xxx
        """
        return (self._config.get('notify_url') or "").strip()
    
    @property
    def notify_timeout(self) -> float:
        """获取通知推送超时时间(秒)"""
        return self._config.get('notify_timeout', 5)
    
    @property
    def notify_on_success(self) -> bool:
        """是否在运行结束时推送汇总通知"""
        return bool(self._config.get('notify_on_success', False))
