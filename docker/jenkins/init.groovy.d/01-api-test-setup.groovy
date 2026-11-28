// ============================================================
// 初始化脚本：创建管理员 + API_TEST 参数化流水线
// 位置：/usr/share/jenkins/ref/init.groovy.d/（首次启动复制到 JENKINS_HOME）
// ============================================================
import jenkins.model.Jenkins
import hudson.security.HudsonPrivateSecurityRealm
import hudson.security.FullControlOnceLoggedInAuthorizationStrategy
import hudson.model.ParametersDefinitionProperty
import hudson.model.ChoiceParameterDefinition
import hudson.model.StringParameterDefinition
import org.jenkinsci.plugins.workflow.job.WorkflowJob
import org.jenkinsci.plugins.workflow.cps.CpsFlowDefinition

def instance = Jenkins.get()
def envVars = System.getenv()

// ---------- 1. 管理员账号 ----------
def adminUser = envVars['JENKINS_ADMIN_USER'] ?: 'admin'
def adminPass = envVars['JENKINS_ADMIN_PASSWORD']
def passwordFile = new File('/var/jenkins_home/admin-initial-password.txt')

def realm = instance.getSecurityRealm()
if (!(realm instanceof HudsonPrivateSecurityRealm)) {
    realm = new HudsonPrivateSecurityRealm(false)
    instance.setSecurityRealm(realm)
}
def exists = realm.getAllUsers().any { it.id == adminUser }
if (!exists) {
    if (!adminPass) {
        // 未显式提供密码：生成随机密码并落盘，避免内置弱默认密码
        def chars = ('a'..'z').join() + ('A'..'Z').join() + ('0'..'9').join()
        def rnd = new java.security.SecureRandom()
        adminPass = (1..20).collect { chars.charAt(rnd.nextInt(chars.length())) }.join()
        passwordFile.text = adminPass
        passwordFile.setReadable(false, false)
        passwordFile.setReadable(true, true)
        passwordFile.setWritable(false, false)
        passwordFile.setWritable(true, true)
        println "[init] 已生成随机管理员密码，见 ${passwordFile}"
    }
    realm.createAccount(adminUser, adminPass)
} else if (!adminPass) {
    println "[init] JENKINS_ADMIN_PASSWORD 未设置，沿用已有管理员密码"
}
if (!(instance.getAuthorizationStrategy() instanceof FullControlOnceLoggedInAuthorizationStrategy)) {
    instance.setAuthorizationStrategy(new FullControlOnceLoggedInAuthorizationStrategy())
}
instance.save()

// ---------- 2. API_TEST 流水线作业 ----------
def pipelineFile = new File('/usr/share/jenkins/ref/api-test.jenkinsfile')
def pipelineScript = pipelineFile.exists()
        ? pipelineFile.text
        : "pipeline { agent any; stages { stage('Noop') { steps { echo 'jenkinsfile missing' } } } }"

def job = instance.getItem('API_TEST')
if (job == null) {
    job = new WorkflowJob(instance, 'API_TEST')
    instance.add(job, 'API_TEST')
}
job.setDescription('API_TEST 接口自动化（Docker Compose）')
job.setDefinition(new CpsFlowDefinition(pipelineScript, true))
// 作业级参数：点击「Build with Parameters」先选参数，再点 Build 执行
job.removeProperty(ParametersDefinitionProperty.class)
job.addProperty(new ParametersDefinitionProperty(
        new ChoiceParameterDefinition('ENV', ['test', 'uat'] as String[], '执行环境'),
        new ChoiceParameterDefinition('CASE_TYPE', ['all', 'api', 'scenario'] as String[], '用例类型'),
        new StringParameterDefinition('CASE', '', '指定接口/链路（逗号分隔，可留空）')
))
job.save()

println "[init] API_TEST 作业已就绪，管理员: ${adminUser}"

// ---------- 3. Allure 命令行工具（配合 allure-jenkins-plugin） ----------
try {
    def allureDesc = instance.getDescriptorByType(
            ru.yandex.qatools.allure.jenkins.tools.AllureCommandlineInstallation.DescriptorImpl.class)
    def installed = allureDesc.getInstallations()
    if (!installed.any { it.name == 'allure' }) {
        allureDesc.setInstallations(new ru.yandex.qatools.allure.jenkins.tools.AllureCommandlineInstallation(
                'allure', '/opt/allure-2.29.0', null))
        allureDesc.save()
    }
    println '[init] Allure 命令行工具已配置'
} catch (Throwable t) {
    println "[init] Allure 工具配置失败: ${t}"
}

// ---------- 4. 首页运行入口 + 作业说明 ----------
instance.setSystemMessage('<div style="padding:8px 0;font-size:15px">API_TEST 接口自动化 &nbsp;▶&nbsp; <a href="/job/API_TEST/build?delay=0sec" style="font-weight:bold">运行（先选择参数）</a></div>')
job.setDescription('运行方式：点击左侧「Build with Parameters」→ 选择 ENV / CASE_TYPE / CASE → 点 Build。结果查看：Test Result（JUnit）与 Allure Report。')
job.save()
instance.save()
println '[init] 已设置首页运行入口与作业说明'