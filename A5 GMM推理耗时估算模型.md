# A5 GMM推理耗时估算模型

### 输入

| 变量        | 含义                         |
| :---------- | :--------------------------- |
| `group_num` | 分组数量                     |
| `batch`     | batch 维度大小，矩阵乘中的 M |
| `k`         | 矩阵乘中的 K                 |
| `n`         | 矩阵乘中的 N                 |
| `data_type` | 数据类型，影响数据量系数     |

### 数据量系数映射

- mxfloat8：数据本身是 fp8，但每 32 个 fp8 元素会额外带一个 scale，所以实际搬运的数据量比原始 fp8 数据多出 1/321/32

  - $$
    data\_factor = 1 + \frac{1}{32} = 1.03125
    $$

### HBM 搬运数据量

$$
HBM = batch \times k \times data\_factor \times group\_num + k \times n \times group\_num \times data\_factor
$$

- 激活矩阵 A，group_num 组 batch * k 的矩阵
- 权重矩阵 B，group_num组 k * n 的矩阵

### L2 搬运数据量

$$
L2 = \max(0, \frac{n}{256} - 1) \times batch\times group\_num  \times k \times data\_factor
+ \max(0, \frac{batch}{256} - 1) \times group\_num \times k \times n \times data\_factor
$$

- 表示从从 L2 到计算单元 的额外搬运量，硬件计算时，在 `n` 和 `batch` 维度按 256 分块。
- 第一项：
  - 如果 `n > 256`，则 `n` 维度会被切成多个块，因为第一次搬运已经包含在 HBM 搬运里了，所以额外搬运次数是 $n/256 - 1$,
  - 每次需要重复搬运 A 矩阵的一部分, 即 $batch\times group\_num  \times k \times data\_factor$
  - 表示：因为 n 维度分块，导致 A 矩阵在 L2 中被重复读取的额外数据量
- 第二项：
  - 同理，如果 `batch > 256`，则 `batch` 维度会被分块
  - 每次需要重复搬运 B 矩阵的一部分，即$ group\_num \times k \times n \times data\_factor $

### 理论搬运耗时

$$
搬运耗时 = \frac{HBM}{1000 \times 1000 \times (4 \times 0.85)}

+ \frac{L2}{1000 \times 1000 \times (5.25 \times 0.85)}
$$

- `HBM` 和 `L2` 的数据量单位是字节
- 除以 `1000 * 1000` 把字节换算成 MB
- `4 * 0.85` 表示 HBM 有效带宽：$ 4 \text{ TB/s} \times 0.85 = 3.4 \text{ TB/s} $$
- `5.25 * 0.85` 表示 L2 有效带宽： $ 5.25 \text{ TB/s} \times 0.85 = 4.4625 \text{ TB/s} $ 
- 最后单位为：微秒us

### 理论 MAC 耗时

$$
MAC耗时 = \frac{group\_num \times batch \times k \times n}{16 \times 32 \times 16 \times 32 \times 1650 \times 0.95}
$$

- 分子：总 MAC 次数
  - $ C[group\_num, batch, n] = A[group\_num, batch, k] \times B[group\_num, k, n] $ 
- 分母：硬件 MAC 算力
- $ MAC耗时(us) = \frac{总MAC次数}{每微秒能完成的MAC次数} $

### 最终理论耗时

$$
理论耗时 = IF(搬运耗时 > MAC耗时, 搬运耗时 + 2.5, MAC耗时 + 2.5)
$$

- 比较搬运耗时和 MAC 耗时， 瓶颈耗时 + 固定开销 2.5 us

### 最终输出

判断：瓶颈为搬运耗时还是MAC耗时

数值：理论耗时的数值