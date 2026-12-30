"""Search vocabulary shared by the preset catalog and the interactive wizard."""

# Keep the spelling used by each community for display. The reverse lookup below
# also accepts a canonical tag, even when it has no separate English spelling.
TAG_ALIASES: dict[str, list[str]] = {
    "ai": ["人工智能", "AI", "artificial-intelligence"],
    "aigc": ["AIGC", "生成式人工智能", "生成式AI", "AI生成内容"],
    "algorithms": ["算法", "algorithm"],
    "analysis": ["分析"],
    "analytics": ["数据分析", "data-analytics"],
    "android": ["Android", "安卓"],
    "angular": ["Angular", "AngularJS"],
    "aws": ["AWS", "亚马逊云", "Amazon Web Services"],
    "azure": ["Azure", "微软云"],
    "backend": ["后端", "back-end"],
    "bigdata": ["大数据", "big-data"],
    "blockchain": ["区块链"],
    "c": ["C", "C语言"],
    "chinese": ["中文"],
    "cicd": ["CI/CD", "持续集成", "持续部署", "持续交付"],
    "cli": ["CLI", "命令行", "command-line"],
    "cpp": ["C++", "CPlusPlus"],
    "cryptography": ["密码学", "加密技术"],
    "css": ["CSS", "层叠样式表"],
    "cv": ["CV", "计算机视觉", "computer-vision"],
    "dataeng": ["数据工程", "data-engineering"],
    "datascience": ["数据科学", "data-science"],
    "datastructure": ["数据结构", "data-structure", "data-structures"],
    "defi": ["DeFi", "去中心化金融"],
    "designpattern": ["设计模式", "design-pattern", "design-patterns"],
    "devops": ["DevOps", "开发运维"],
    "distributed": ["分布式", "分布式系统", "distributed-systems"],
    "django": ["Django"],
    "dl": ["DL", "深度学习", "deep-learning"],
    "docker": ["Docker", "容器", "容器化"],
    "editor": ["编辑器", "代码编辑器"],
    "embedded": ["嵌入式", "嵌入式系统"],
    "embodied": ["具身智能", "embodied-ai"],
    "es": ["ES", "Elasticsearch"],
    "ethereum": ["ETH", "以太坊"],
    "flutter": ["Flutter"],
    "frontend": ["前端", "front-end"],
    "gcp": ["GCP", "谷歌云", "Google Cloud"],
    "golang": ["Go", "Go语言"],
    "hardware": ["硬件"],
    "html": ["HTML", "超文本标记语言"],
    "ios": ["iOS"],
    "java": ["Java"],
    "javascript": ["JavaScript", "JS", "js", "ECMAScript"],
    "k8s": ["Kubernetes", "K8s"],
    "kernel": ["内核"],
    "kotlin": ["Kotlin"],
    "linux": ["Linux"],
    "llm": ["LLM", "大模型", "大语言模型", "large-language-model"],
    "llm-inference": ["大模型推理", "LLM推理"],
    "maker": ["创客"],
    "microservice": ["微服务", "microservices"],
    "ml": ["ML", "机器学习", "machine-learning"],
    "mongo": ["MongoDB"],
    "mysql": ["MySQL"],
    "neovim": ["Neovim", "nvim"],
    "news": ["新闻"],
    "nextjs": ["Next.js"],
    "nft": ["NFT", "非同质化代币"],
    "nlp": ["NLP", "自然语言处理", "natural-language-processing"],
    "nodejs": ["Node.js"],
    "os": ["OS", "操作系统", "operating-system"],
    "performance": ["性能", "性能优化"],
    "php": ["PHP"],
    "pl": ["PL", "编程语言", "programming-language"],
    "postgres": ["PostgreSQL", "PG"],
    "python": ["Python", "Py"],
    "react": ["React", "React.js", "ReactJS"],
    "redis": ["Redis"],
    "research": ["研究"],
    "rl": ["RL", "强化学习", "reinforcement-learning"],
    "rn": ["RN", "React Native", "react-native"],
    "robotics": ["机器人学", "机器人技术"],
    "ruby": ["Ruby"],
    "rust": ["Rust", "Rust语言"],
    "science": ["科学"],
    "security": ["安全", "信息安全", "网络安全", "cybersecurity"],
    "serverless": ["无服务器", "函数计算"],
    "sglang": ["SGLang"],
    "smart-contract": ["智能合约", "smart-contracts"],
    "spring": ["Spring", "Spring Boot"],
    "svelte": ["Svelte"],
    "swift": ["Swift"],
    "systems": ["系统"],
    "terminal": ["终端"],
    "terraform": ["Terraform"],
    "testing": ["测试", "软件测试"],
    "theory": ["理论"],
    "tools": ["工具"],
    "trending": ["趋势"],
    "typescript": ["TypeScript", "TS"],
    "vue": ["Vue", "Vue.js", "VueJS"],
    "zig": ["Zig"],
}

_REVERSE_MAP: dict[str, str] = {
    spelling.casefold(): key
    for key, spellings in TAG_ALIASES.items()
    for spelling in spellings
}


def get_tag_aliases(tag: str) -> list[str]:
    """Return the alternate forms registered for a canonical tag."""
    return list(TAG_ALIASES.get(tag.casefold(), ()))


def resolve_tag_alias(input_str: str) -> str:
    """Return a catalog key, normalizing custom tags in the same way."""
    normalized = input_str.strip().casefold()
    return _REVERSE_MAP.get(normalized, normalized)
